# NETWATER REST & WebSocket API Reference

## Health Check
- `GET /api/health`
  - Returns system operational status, database connectivity, timestamp, and simulation state.
  - Sample response:
    ```json
    {
      "status": "healthy",
      "app_name": "NETWATER - Smart Water SCADA & Network Simulator",
      "version": "1.0.0",
      "database": "connected",
      "timestamp": "2026-11-11T15:40:00Z",
      "simulation": {
        "is_running": true,
        "is_paused": false,
        "speed": 1.0
      }
    }
    ```

## Core Resources
- **Devices**: `GET /api/devices`, `GET /api/devices/{id}`, `POST /api/devices/{id}/control`
- **Telemetry**: `GET /api/telemetry/live`, `GET /api/telemetry/balance`, `GET /api/telemetry/export`
- **Network**: `GET /api/network/topology`, `POST /api/network/links/{id}/status`, `POST /api/network/repair`
- **Alarms**: `GET /api/alarms`, `POST /api/alarms/{id}/acknowledge`, `POST /api/alarms/auto-mitigate`
- **Simulation**: `GET /api/simulation/state`, `POST /api/simulation/control`, `POST /api/simulation/anomaly`
- **WebSocket**: `WS /ws/telemetry`
