import os
import json
import base64
import uuid
import logging
from datetime import datetime, timezone
from decimal import Decimal

import boto3
from botocore.exceptions import ClientError

dynamodb = boto3.resource("dynamodb")
s3 = boto3.client("s3")

vehicles_table = dynamodb.Table(os.environ["VEHICLES_TABLE"])
alerts_table = dynamodb.Table(os.environ["ALERTS_TABLE"])
bucket_name = os.environ["TELEMETRY_BUCKET"]

logger = logging.getLogger()
logger.setLevel(logging.INFO)


def detect_alert(telemetry):
    temp = float(telemetry.get("engine_temp_c", 0))
    battery = float(telemetry.get("battery_pct", 100))
    speed = float(telemetry.get("speed_kmh", 0))
    faults = telemetry.get("fault_codes", [])

    if temp >= 105:
        return "engine_temperature", "HIGH", f"Engine temperature is {temp}°C"

    if battery <= 20:
        return "low_battery", "HIGH", f"Battery is only {battery}%"

    if speed >= 110:
        return "high_speed", "MEDIUM", f"Vehicle speed is {speed} km/h"

    if faults:
        return "vehicle_fault", "HIGH", f"Fault codes detected: {faults}"

    return None


def lambda_handler(event, context):
    accepted = []

    for record in event["Records"]:
        raw = base64.b64decode(record["kinesis"]["data"])

        telemetry = json.loads(
            raw,
            parse_float=Decimal
        )

        timestamp = telemetry["ts"]

        dt = datetime.fromisoformat(
            timestamp.replace("Z", "+00:00")
        )

        event_time_ms = int(dt.timestamp() * 1000)
        telemetry["event_time_ms"] = event_time_ms

        try:
            vehicles_table.put_item(
                Item=telemetry,
                ConditionExpression=(
                    "attribute_not_exists(event_time_ms) "
                    "OR event_time_ms < :incoming"
                ),
                ExpressionAttributeValues={
                    ":incoming": event_time_ms
                }
            )

            accepted.append(telemetry)

        except ClientError as error:
            if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                logger.info(json.dumps({
                    "event": "duplicate_or_old_event",
                    "vehicle_id": telemetry["vehicle_id"]
                }))
                continue

            raise

        alert = detect_alert(telemetry)

        if alert:
            alert_type, severity, message = alert

            alerts_table.put_item(
                Item={
                    "vehicle_id": telemetry["vehicle_id"],
                    "ts": telemetry["ts"],
                    "alert_type": alert_type,
                    "severity": severity,
                    "message": message
                }
            )

            logger.warning(json.dumps({
                "event": "alert_created",
                "vehicle_id": telemetry["vehicle_id"],
                "alert_type": alert_type,
                "severity": severity
            }))

    if accepted:
        now = datetime.now(timezone.utc)

        key = (
            f"telemetry/dt={now:%Y-%m-%d}/"
            f"hour={now:%H}/"
            f"{uuid.uuid4()}.json"
        )

        s3.put_object(
            Bucket=bucket_name,
            Key=key,
            Body=json.dumps(accepted, default=str),
            ContentType="application/json"
        )

    logger.info(json.dumps({
        "event": "batch_processed",
        "accepted": len(accepted),
        "received": len(event["Records"])
    }))

    return {"processed": len(accepted)}
