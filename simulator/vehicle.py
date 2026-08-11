import math
import random
from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass
class Vehicle:
    vehicle_id: str
    lat: float
    lon: float
    speed_kmh: float
    battery_pct: float
    engine_temp_c: float
    heading_deg: float = 0.0

    def update(self):
        # Realistic gradual changes
        self.speed_kmh = max(
            0,
            min(120, self.speed_kmh + random.uniform(-3, 3))
        )

        self.heading_deg = (
            self.heading_deg + random.uniform(-8, 8)
        ) % 360

        # Distance travelled in one second
        distance_km = self.speed_kmh / 3600

        heading_rad = math.radians(self.heading_deg)

        delta_lat = (
            distance_km * math.cos(heading_rad)
        ) / 111

        lon_scale = max(
            0.1,
            111 * math.cos(math.radians(self.lat))
        )

        delta_lon = (
            distance_km * math.sin(heading_rad)
        ) / lon_scale

        self.lat += delta_lat
        self.lon += delta_lon

        self.battery_pct = max(
            0,
            self.battery_pct - random.uniform(0.001, 0.008)
        )

        target_temp = 78 + self.speed_kmh * 0.12

        self.engine_temp_c += (
            target_temp - self.engine_temp_c
        ) * 0.08

    def telemetry(self):
        return {
            "vehicle_id": self.vehicle_id,
            "ts": datetime.now(timezone.utc).isoformat(),
            "lat": round(self.lat, 6),
            "lon": round(self.lon, 6),
            "speed_kmh": round(self.speed_kmh, 1),
            "battery_pct": round(self.battery_pct, 1),
            "engine_temp_c": round(self.engine_temp_c, 1),
            "heading_deg": round(self.heading_deg, 1),
            "fault_codes": [],
            "event_type": "telemetry"
        }
