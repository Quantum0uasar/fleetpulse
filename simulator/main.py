import json
import os
import random
import time

import boto3

from vehicle import Vehicle


FLEET_SIZE = int(os.getenv("FLEET_SIZE", "3"))
STREAM_NAME = os.getenv(
    "STREAM_NAME",
    "fleetpulse-telemetry"
)
REGION = os.getenv("AWS_REGION", "us-east-2")

kinesis = boto3.client(
    "kinesis",
    region_name=REGION
)

vehicles = []

for i in range(FLEET_SIZE):
    vehicles.append(
        Vehicle(
            vehicle_id=f"veh_{i:04d}",
            lat=43.6532 + random.uniform(-0.04, 0.04),
            lon=-79.3832 + random.uniform(-0.04, 0.04),
            speed_kmh=random.uniform(25, 75),
            battery_pct=random.uniform(60, 95),
            engine_temp_c=random.uniform(78, 92),
            heading_deg=random.uniform(0, 360),
        )
    )


print("FleetPulse Realistic Simulator")
print(f"Vehicles: {FLEET_SIZE}")
print("--------------------------------")

cycle = 0

while True:
    cycle += 1

    for vehicle in vehicles:
        vehicle.update()
        event = vehicle.telemetry()

        # Demo anomaly every ~20 seconds
        if (
            vehicle.vehicle_id == "veh_0001"
            and cycle % 20 == 0
        ):
            event["engine_temp_c"] = 110.0
            print("⚠ DEMO ANOMALY:", vehicle.vehicle_id)

        kinesis.put_record(
            StreamName=STREAM_NAME,
            PartitionKey=vehicle.vehicle_id,
            Data=json.dumps(event).encode("utf-8"),
        )

        print(
            vehicle.vehicle_id,
            f"{event['speed_kmh']} km/h",
            f"heading={event['heading_deg']}°"
        )

    time.sleep(1)
