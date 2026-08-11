from simulator.vehicle import Vehicle


def test_vehicle_update():
    vehicle = Vehicle(
        vehicle_id="veh_test",
        lat=43.6532,
        lon=-79.3832,
        speed_kmh=50,
        battery_pct=80,
        engine_temp_c=85
    )

    vehicle.update()

    assert 0 <= vehicle.speed_kmh <= 120
    assert 0 <= vehicle.battery_pct <= 100
    assert 60 <= vehicle.engine_temp_c <= 120


def test_telemetry_format():
    vehicle = Vehicle(
        "veh_test", 43.6532, -79.3832, 50, 80, 85
    )

    event = vehicle.telemetry()

    assert event["vehicle_id"] == "veh_test"
    assert event["event_type"] == "telemetry"
    assert "lat" in event
    assert "lon" in event
    assert "ts" in event