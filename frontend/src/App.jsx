import { useEffect, useMemo, useState } from "react";
import {
  CircleMarker,
  MapContainer,
  Popup,
  TileLayer,
} from "react-leaflet";

import "leaflet/dist/leaflet.css";
import "./index.css";


function App() {
  const [vehicles, setVehicles] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [connected, setConnected] = useState(false);
  const [selectedVehicle, setSelectedVehicle] = useState(null);
  const [lastUpdated, setLastUpdated] = useState(null);

  useEffect(() => {
    let socket;
    let retryTimer;

    function connect() {
      socket = new WebSocket(
  "ws://3.145.132.13:8000/live-dashboard"
);

      socket.onopen = () => {
        setConnected(true);
      };

      socket.onmessage = (event) => {
        const data = JSON.parse(event.data);

        if (data.type === "dashboard_update") {
          setVehicles(data.vehicles || []);
          setAlerts(data.alerts || []);
          setLastUpdated(new Date());
        }
      };

      socket.onclose = () => {
        setConnected(false);
        retryTimer = setTimeout(connect, 2000);
      };

      socket.onerror = () => {
        socket.close();
      };
    }

    connect();

    return () => {
      clearTimeout(retryTimer);
      socket?.close();
    };
  }, []);

  const alertVehicles = useMemo(
    () => new Set(alerts.map((alert) => alert.vehicle_id)),
    [alerts]
  );

  const stats = useMemo(() => {
    if (!vehicles.length) {
      return {
        active: 0,
        speed: 0,
        battery: 0,
        alerts: alerts.length,
      };
    }

    const averageSpeed =
      vehicles.reduce(
        (sum, vehicle) =>
          sum + Number(vehicle.speed_kmh || 0),
        0
      ) / vehicles.length;

    const averageBattery =
      vehicles.reduce(
        (sum, vehicle) =>
          sum + Number(vehicle.battery_pct || 0),
        0
      ) / vehicles.length;

    return {
      active: vehicles.length,
      speed: averageSpeed.toFixed(1),
      battery: averageBattery.toFixed(1),
      alerts: alerts.length,
    };
  }, [vehicles, alerts]);

  function markerColor(vehicle) {
    if (alertVehicles.has(vehicle.vehicle_id)) {
      return "#ff5d73";
    }

    if (Number(vehicle.engine_temp_c) >= 100) {
      return "#f5a524";
    }

    return "#55d98a";
  }

  function severityClass(severity) {
    if (severity === "HIGH") return "severity high";
    if (severity === "MEDIUM") return "severity medium";
    return "severity low";
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <div className="logo-mark">FP</div>

          <div>
            <h1>FleetPulse</h1>
            <p>Real-Time Fleet Intelligence</p>
          </div>
        </div>

        <div className="header-status">
          <div className="region-pill">
            AWS · us-east-2
          </div>

          <div
            className={
              connected
                ? "connection-pill connected"
                : "connection-pill disconnected"
            }
          >
            <span className="pulse-dot" />
            {connected ? "LIVE STREAM" : "DISCONNECTED"}
          </div>
        </div>
      </header>

      <section className="hero">
        <div>
          <span className="eyebrow">
            FLEET OPERATIONS
          </span>

          <h2>Live Operations Center</h2>

          <p>
            Monitor vehicle location, performance,
            health and anomalies in real time.
          </p>
        </div>

        <div className="updated">
          <span>Last update</span>

          <strong>
            {lastUpdated
              ? lastUpdated.toLocaleTimeString()
              : "Waiting..."}
          </strong>
        </div>
      </section>

      <section className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-head">
            <span>ACTIVE VEHICLES</span>
            <span className="mini-dot green" />
          </div>

          <strong>{stats.active}</strong>
          <small>Connected to fleet</small>
        </div>

        <div className="kpi-card">
          <div className="kpi-head">
            <span>AVERAGE SPEED</span>
            <span>↗</span>
          </div>

          <strong>{stats.speed}</strong>
          <small>km/h fleet average</small>
        </div>

        <div className="kpi-card">
          <div className="kpi-head">
            <span>AVG. BATTERY</span>
            <span>⚡</span>
          </div>

          <strong>{stats.battery}%</strong>
          <small>Across active fleet</small>
        </div>

        <div
          className={
            stats.alerts
              ? "kpi-card alert-kpi"
              : "kpi-card"
          }
        >
          <div className="kpi-head">
            <span>RECENT ALERTS</span>
            <span className="mini-dot red" />
          </div>

          <strong>{stats.alerts}</strong>
          <small>
            {stats.alerts
              ? "Requires attention"
              : "No current warnings"}
          </small>
        </div>
      </section>

      <main className="main-grid">
        <section className="panel map-panel">
          <div className="panel-header">
            <div>
              <div className="panel-title">
                Live Fleet Map
              </div>

              <div className="panel-subtitle">
                GPS telemetry · Toronto
              </div>
            </div>

            <div className="vehicle-count">
              {vehicles.length} VEHICLES
            </div>
          </div>

          <MapContainer
            center={[43.6532, -79.3832]}
            zoom={11}
            className="map"
          >
            <TileLayer
              attribution="&copy; OpenStreetMap"
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />

            {vehicles.map((vehicle) => (
              <CircleMarker
                key={vehicle.vehicle_id}
                center={[
                  Number(vehicle.lat),
                  Number(vehicle.lon),
                ]}
                radius={10}
                pathOptions={{
                  color: markerColor(vehicle),
                  fillColor: markerColor(vehicle),
                  fillOpacity: 0.9,
                  weight: 3,
                }}
                eventHandlers={{
                  click: () =>
                    setSelectedVehicle(vehicle),
                }}
              >
                <Popup>
                  <strong>
                    {vehicle.vehicle_id}
                  </strong>

                  <br />

                  Speed: {vehicle.speed_kmh} km/h

                  <br />

                  Battery: {vehicle.battery_pct}%

                  <br />

                  Engine: {vehicle.engine_temp_c}°C
                </Popup>
              </CircleMarker>
            ))}
          </MapContainer>
        </section>

        <aside className="panel vehicle-panel">
          <div className="panel-header">
            <div>
              <div className="panel-title">
                Fleet Vehicles
              </div>

              <div className="panel-subtitle">
                Live telemetry
              </div>
            </div>
          </div>

          <div className="vehicle-list">
            {vehicles.map((vehicle) => {
              const hasAlert =
                alertVehicles.has(vehicle.vehicle_id);

              return (
                <button
                  key={vehicle.vehicle_id}
                  className={
                    selectedVehicle?.vehicle_id ===
                    vehicle.vehicle_id
                      ? "vehicle-row selected"
                      : "vehicle-row"
                  }
                  onClick={() =>
                    setSelectedVehicle(vehicle)
                  }
                >
                  <div className="vehicle-row-top">
                    <div>
                      <span
                        className={
                          hasAlert
                            ? "vehicle-indicator danger"
                            : "vehicle-indicator"
                        }
                      />

                      <strong>
                        {vehicle.vehicle_id}
                      </strong>
                    </div>

                    <strong className="speed">
                      {vehicle.speed_kmh} km/h
                    </strong>
                  </div>

                  <div className="vehicle-row-bottom">
                    <span>
                      Battery {vehicle.battery_pct}%
                    </span>

                    <span>
                      {vehicle.engine_temp_c}°C
                    </span>
                  </div>
                </button>
              );
            })}
          </div>

          {selectedVehicle && (
            <div className="vehicle-detail">
              <div className="detail-title">
                <div>
                  <small>SELECTED VEHICLE</small>

                  <h3>
                    {selectedVehicle.vehicle_id}
                  </h3>
                </div>

                <span className="operational">
                  ACTIVE
                </span>
              </div>

              <div className="detail-grid">
                <div>
                  <span>Speed</span>
                  <strong>
                    {selectedVehicle.speed_kmh}
                    <small> km/h</small>
                  </strong>
                </div>

                <div>
                  <span>Battery</span>
                  <strong>
                    {selectedVehicle.battery_pct}
                    <small>%</small>
                  </strong>
                </div>

                <div>
                  <span>Engine Temp</span>
                  <strong>
                    {selectedVehicle.engine_temp_c}
                    <small>°C</small>
                  </strong>
                </div>

                <div>
                  <span>Faults</span>
                  <strong>
                    {selectedVehicle.fault_codes?.length ||
                      0}
                  </strong>
                </div>
              </div>
            </div>
          )}
        </aside>
      </main>

      <section className="bottom-grid">
        <div className="panel alerts-panel">
          <div className="panel-header">
            <div>
              <div className="panel-title">
                Recent Alerts
              </div>

              <div className="panel-subtitle">
                Automated anomaly detection
              </div>
            </div>

            <span className="alert-total">
              {alerts.length}
            </span>
          </div>

          <div className="alert-list">
            {!alerts.length && (
              <div className="empty-state">
                No anomalies detected.
              </div>
            )}

            {alerts.map((alert, index) => (
              <div
                className="alert-row"
                key={`${alert.vehicle_id}-${alert.ts}-${index}`}
              >
                <div className="alert-icon">!</div>

                <div className="alert-content">
                  <div className="alert-top">
                    <strong>
                      {alert.alert_type
                        ?.replaceAll("_", " ")
                        .toUpperCase()}
                    </strong>

                    <span
                      className={severityClass(
                        alert.severity
                      )}
                    >
                      {alert.severity}
                    </span>
                  </div>

                  <p>{alert.message}</p>

                  <small>
                    {alert.vehicle_id} ·{" "}
                    {new Date(
                      alert.ts
                    ).toLocaleTimeString()}
                  </small>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="panel architecture-panel">
          <div className="panel-header">
            <div>
              <div className="panel-title">
                Streaming Pipeline
              </div>

              <div className="panel-subtitle">
                End-to-end system status
              </div>
            </div>

            <span className="healthy">
              ● HEALTHY
            </span>
          </div>

          <div className="pipeline">
            <div className="pipeline-node">
              <small>01</small>
              <strong>Simulator</strong>
              <span>Python telemetry</span>
            </div>

            <div className="arrow">→</div>

            <div className="pipeline-node">
              <small>02</small>
              <strong>Kinesis</strong>
              <span>Streaming</span>
            </div>

            <div className="arrow">→</div>

            <div className="pipeline-node">
              <small>03</small>
              <strong>Lambda</strong>
              <span>Processing</span>
            </div>

            <div className="arrow">→</div>

            <div className="pipeline-node">
              <small>04</small>
              <strong>DynamoDB</strong>
              <span>Live state</span>
            </div>

            <div className="arrow">→</div>

            <div className="pipeline-node">
              <small>05</small>
              <strong>FastAPI</strong>
              <span>WebSocket</span>
            </div>
          </div>
        </div>
      </section>

      <footer>
        FleetPulse · Real-Time Vehicle Telemetry Platform
      </footer>
    </div>
  );
}

export default App;
