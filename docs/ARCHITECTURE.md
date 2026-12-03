# NETWATER Technical Architecture

## Overview
NETWATER is built with an enterprise-grade modular architecture running locally on a single laptop:

```
NETWATER/
├── backend/            # FastAPI REST & WebSocket Backend
│   ├── app/
│   │   ├── api/        # Endpoint routers (devices, alarms, network, simulation, telemetry)
│   │   ├── models/     # SQLAlchemy 2.0 ORM entities
│   │   ├── schemas/    # Pydantic v2 validation schemas
│   │   └── services/   # Virtual Sensor Engine & Network Simulator
├── frontend/           # Zero-build HTML5, CSS3, ES6+ Dark Cyber UI
│   ├── css/            # Industrial IoT and Dark Cyber stylesheets
│   └── js/             # Interactive Canvas SCADA, Network topology, i18n
├── database/           # Database initialization and migration helpers
├── simulator/          # Simulation engines interfaces
├── docs/               # Technical documentation
├── scripts/            # Cross-platform execution & testing scripts
└── tests/              # Automated test suites
```

## Security & Concurrency
- Fast asynchronous I/O powered by Starlette & AnyIO.
- CORS configured for secure local development.
- SQLite foreign key pragma enabled; thread safety guaranteed with clean session teardown.
