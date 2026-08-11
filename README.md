# FleetPulse

Real-time AWS vehicle telemetry platform using Kinesis, Lambda, DynamoDB, FastAPI, WebSockets, Docker, ECS Fargate, and React.

## Performance

- 10/10 successful API requests
- 640.10 ms average latency
- 716.92 ms P95 latency
- 13.52 requests/sec

## Architecture

Simulator → Kinesis → Lambda → DynamoDB/S3 → FastAPI on ECS Fargate → WebSocket → React Dashboard
