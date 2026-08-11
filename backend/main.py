import asyncio
import json
import logging
import time
from collections import defaultdict, deque
from decimal import Decimal

import boto3
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse

app = FastAPI(title="FleetPulse API")

dynamodb = boto3.resource("dynamodb", region_name="us-east-2")
vehicles_table = dynamodb.Table("fleetpulse-vehicles-live")
alerts_table = dynamodb.Table("fleetpulse-alerts")

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("fleetpulse")

# Basic local rate limiter
RATE_LIMIT = 20
RATE_WINDOW_SECONDS = 10
request_history = defaultdict(deque)


def clean(value):
    if isinstance(value, Decimal):
        return float(value)

    if isinstance(value, list):
        return [clean(x) for x in value]

    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}

    return value


@app.middleware("http")
async def rate_limit_and_log(request: Request, call_next):
    client_ip = request.client.host if request.client else "unknown"
    now = time.time()

    history = request_history[client_ip]

    while history and now - history[0] > RATE_WINDOW_SECONDS:
        history.popleft()

    if len(history) >= RATE_LIMIT:
        logger.warning(json.dumps({
            "event": "rate_limit",
            "client": client_ip,
            "path": request.url.path
        }))

        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded"}
        )

    history.append(now)

    start = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - start) * 1000, 2)

    logger.info(json.dumps({
        "event": "http_request",
        "method": request.method,
        "path": request.url.path,
        "status": response.status_code,
        "duration_ms": duration_ms
    }))

    return response


@app.get("/healthz")
def health():
    return {"status": "ok"}


@app.get("/vehicles")
def vehicles():
    response = vehicles_table.scan(Limit=100)
    items = [clean(item) for item in response.get("Items", [])]

    return {
        "count": len(items),
        "vehicles": items
    }


@app.get("/vehicles/{vehicle_id}")
def vehicle(vehicle_id: str):
    response = vehicles_table.get_item(
        Key={"vehicle_id": vehicle_id}
    )

    item = response.get("Item")

    if not item:
        raise HTTPException(
            status_code=404,
            detail="Vehicle not found"
        )

    return clean(item)


@app.get("/alerts")
def alerts():
    response = alerts_table.scan(Limit=100)
    items = [clean(item) for item in response.get("Items", [])]

    return {
        "count": len(items),
        "alerts": items
    }


@app.get("/stats")
def stats():
    response = vehicles_table.scan(Limit=100)
    vehicles = response.get("Items", [])

    if not vehicles:
        return {
            "active_vehicles": 0,
            "average_speed_kmh": 0,
            "average_battery_pct": 0
        }

    speeds = [float(v.get("speed_kmh", 0)) for v in vehicles]
    batteries = [float(v.get("battery_pct", 0)) for v in vehicles]

    return {
        "active_vehicles": len(vehicles),
        "average_speed_kmh": round(sum(speeds) / len(speeds), 2),
        "average_battery_pct": round(sum(batteries) / len(batteries), 2)
    }


@app.websocket("/live")
async def live_feed(websocket: WebSocket):
    await websocket.accept()

    try:
        while True:
            response = await asyncio.to_thread(
                vehicles_table.scan,
                Limit=100
            )

            vehicles = [
                clean(item)
                for item in response.get("Items", [])
            ]

            await websocket.send_json({
                "type": "vehicle_update",
                "vehicles": vehicles
            })

            await asyncio.sleep(1)

    except WebSocketDisconnect:
        pass

@app.websocket("/live-dashboard")
async def live_dashboard(websocket: WebSocket):
    await websocket.accept()

    try:
        while True:
            vehicles_response, alerts_response = await asyncio.gather(
                asyncio.to_thread(
                    vehicles_table.scan,
                    Limit=100
                ),
                asyncio.to_thread(
                    alerts_table.scan,
                    Limit=50
                )
            )

            vehicles = [
                clean(item)
                for item in vehicles_response.get("Items", [])
            ]

            alerts = [
                clean(item)
                for item in alerts_response.get("Items", [])
            ]

            alerts.sort(
                key=lambda item: item.get("ts", ""),
                reverse=True
            )

            await websocket.send_json({
                "type": "dashboard_update",
                "vehicles": vehicles,
                "alerts": alerts[:10]
            })

            await asyncio.sleep(1)

    except WebSocketDisconnect:
        pass
