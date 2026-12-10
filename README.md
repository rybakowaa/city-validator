# City Validator / GEMM

**Built in 4 hours at a hackathon.**

**[Open the interactive demo](https://gemm-city-validator.spunky-larch-0169.chatgpt.site)** · No installation or local server needed.

A map-first urban intelligence platform that turns visual signals into
community-verified physical-world incidents and operational risk forecasts.

GEMM analyses camera frames and citizen uploads for waste, road damage,
accessibility obstructions, vandalism, infrastructure damage, and environmental
hazards. AI detections are treated as candidates until independent people answer
one binary question on location. Verified history then drives simulated hotspot
predictions and inspection-frequency recommendations for city services.

## Screenshots

Captured from the running local project. The public demo uses saved camera
evidence; forecasts and rewards are simulations.

**Incident map & AI evidence**

![London incident map with Gemma camera evidence and a location-based validation card](docs/screenshots/live-incidents.png)

**On-site validation**

![Demo arrival confirmed, with Yes and No answers enabled](docs/screenshots/onsite-validation.png)

**Risk forecasts & inspection planning**

![Simulated London risk zones with incident probability and recommended inspection frequency](docs/screenshots/predictions.png)

## Core capabilities

- Local Gemma 3 vision analysis through Ollama, with structured categories,
  confidence, and bounding boxes.
- Camera-aware GeoJSON/PostGIS localisation using coordinates, heading, FOV,
  and optional homography calibration.
- Temporal grouping and geographical deduplication of repeated observations.
- GPS-backed YES/NO validation, weighted consensus, reputation, and GEM rewards.
- MapLibre live-incident and prediction maps with street-level risk polygons.
- MinIO evidence storage, Redis workers, reporting adapters, and an optional
  EVM/Merkle audit layer.

## Architecture

```mermaid
flowchart TD
    A[Camera feeds and citizen uploads] --> B[Frame ingestion]
    B --> C[Gemma vision analysis]
    C --> D[Observation]
    D --> E[Temporal grouping and deduplication]
    E --> F[Geo-localised candidate incident]
    F --> G[On-site YES / NO validation]
    G --> H[Reputation-weighted consensus]
    H --> I[Verified incident]
    I --> J[Merkle and EVM audit proof]
    I --> K[Authority report]
    K --> L[Resolution validation]
    L --> M[Resolved incident history]
    M --> N[Risk and hotspot simulation]
    N --> O[Recommended inspection schedule]
```

PostgreSQL/PostGIS is the system of record. Redis carries asynchronous analysis
jobs, MinIO keeps image evidence off-chain, and the Solidity contract stores only
cryptographic proofs. See [the detailed architecture](docs/ARCHITECTURE.md).

## Tech stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js, React, TypeScript, MapLibre, OpenStreetMap |
| API and AI pipeline | Python, FastAPI, SQLAlchemy, Ollama, Gemma 3 |
| Data and queues | PostgreSQL, PostGIS, Redis, MinIO |
| Audit layer | Solidity, Anvil, EVM, SHA-256, Merkle trees |
| Runtime | Docker Compose |

## Prerequisites

The instructions below run the full backend and local AI pipeline. `localhost`
links work only on the computer running the project.

- Docker Desktop with Docker Compose
- At least 8 GB of free memory recommended
- Approximately 5 GB of free disk space for containers and the Gemma model

## Quick start

Clone the repository, create the local environment file, and start the stack:

```bash
git clone https://github.com/rybakowaa/city-validator.git
cd city-validator
cp .env.example .env
docker compose up -d --build
```

Check the services:

```bash
docker compose ps
curl http://localhost:8000/health
```

- Product: http://localhost:3001 (port 3000 was already occupied in this workspace)
- API: http://localhost:8000
- Swagger: http://localhost:8000/docs
- MinIO console: http://localhost:9001 (`minio` / `minio-dev-password`)
- Ollama: http://localhost:11434 (`gemma3:4b`, local vision)
- Sim camera 01 (waste): http://localhost:8090/cameras/waste-camera.png
- Sim camera 02 (road damage): http://localhost:8090/cameras/road-camera.png
- Public live camera: EarthCam / Abbey Road crossing (`DAMAGED_ROAD_MARKINGS` candidate).
- Public live camera: Darlington Hotel / Sussex Gardens (`ILLEGAL_DUMPING` candidate).

The two public-camera incidents were created from repeated current frames by the
same Gemma + temporal pipeline as every other detection. Their cards are labelled
`PUBLIC LIVE CAMERA`; the Sussex Gardens result also carries a human-QA audit note
that rejects traffic cones and normalises the visible refuse bags.
- Local EVM RPC: http://localhost:8545 (Anvil, chain id `31337`)
- Audit relayer: http://localhost:8787

The first start downloads the local vision model (about 3.3 GB), so it takes longer than later starts.

## Demo walkthrough

1. Open http://localhost:3001 in a fresh browser tab.
2. Stay in **Live incidents**, select a red area and inspect the Gemma evidence image and projected location.
3. Press **Simulate arrival**, then answer **Yes** or **No**. The backend records an on-site check-in and the UI adds `+5 GEM` to the wallet.
4. Switch to **Predictions**. Click red, yellow and green risk zones to inspect the simulated probability, peak window and recommended checks per day.

The prediction layer is deliberately labelled **Simulation**. Its probability combines deterministic demo patterns with real incident history stored in this local database; it is not presented as a trained production forecast.

Create an active demo candidate:

```bash
curl -X POST http://localhost:8000/demo/bootstrap
```

Scan a real photo with local Gemma and immediately receive its AI bounding box
plus the camera-projected map area:

```bash
curl -F "image=@street-frame.jpg" http://localhost:8000/cameras/1/scan
```

The selected camera supplies latitude, longitude, heading and horizontal FOV.
Gemma supplies the incident category, subcategory, confidence and normalized `bbox`.
The backend converts that `bbox` into a deterministic GeoJSON/PostGIS polygon;
after three matching observations it is persisted as an incident. The map UI
also exposes this flow through **Scan photo · Gemma**.

Run one complete incident through detection, temporal grouping, validation, reporting, Merkle anchoring and resolution:

```bash
curl -X POST http://localhost:8000/demo/run-e2e
```

Load the official ONS December 2025 London borough boundaries into PostGIS:

```bash
curl -X POST http://localhost:8000/authorities/sync-london
```

Check every integration without triggering external side effects:

```bash
curl http://localhost:8000/system/integrations
```

Inspect the full incident taxonomy used by Gemma, validation and reporting:

```bash
curl http://localhost:8000/taxonomy
```

Inspect forecast zones and operational recommendations:

```bash
curl http://localhost:8000/predictions/zones
curl http://localhost:8000/predictions/recommendations
```

## Implemented stages

1. FastAPI, PostgreSQL/PostGIS and cameras.
2. Snapshot capture, uploads, timestamps, SHA-256 evidence and local/S3 storage adapters.
3. Local Ollama/Gemma 3 photo scanning, model-derived bounding boxes, deterministic demo AI, external VLM webhook boundary and observations.
4. Manual labels and precision/recall endpoint (`/evaluation/metrics`). Dataset collection remains real-world work.
5–6. Temporal persistence and camera/category/time deduplication.
7. Heading/FOV/model-bbox uncertainty polygons in PostGIS, with immediate GeoJSON scan previews.
8–9. Full-screen MapLibre/OpenStreetMap map, selected areas, connector and one-question card.
10–11. Accounts, signed bearer sessions and a no-repeat validation queue.
12–15. Majority-ready weighted consensus, public/hidden reputation fields and gold tasks.
16–17. Non-transferable GEM ledger, marketplace and redemption flow.
18–19. Canonical incident hashes, Merkle proofs, a locally deployed Solidity contract, real Anvil transactions and reputation checkpoints.
20–21. Official ONS borough polygons, Open311/webhook adapters, operator-confirmed report flow and resolution validation.
22. Four-point homography calibration and smaller V2 polygons.
23. Redis worker and scheduler for recurring capture and VLM processing.
24. Multi-category Gemma detector for waste, roads, accessibility, infrastructure, vandalism and environmental incidents.
25. Public snapshot and fleet/upload source types share the same ingestion model, with evidence active in MinIO. Two self-hosted online simulation feeds are registered automatically and continuously ingested in local Docker.
26. On-site validation check-ins with device GPS or an explicitly marked demo position, stored distance evidence and immediate wallet balance updates.
27. A history-aware simulation forecast API, red/yellow/green risk polygons and check-frequency recommendations.

## Build the public demo

To build the browser-only public demo with bundled sample data:

```bash
cd frontend
npm ci
npm run build:demo
# Serve the generated out/ directory with any static web host.
```

The public demo supports map exploration, simulated arrival, YES/NO validation,
browser-local GEM rewards, and forecast exploration. Photo scanning requires the
full local stack. Demo answers do not change the project's database and demo
reward codes have no real-world value.

## Test

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest

cd ../frontend
npm install
npm run lint
npm run build
```

See [architecture](docs/ARCHITECTURE.md), [integration status](docs/INTEGRATIONS.md), [privacy](docs/PRIVACY.md), and [production integration notes](docs/PRODUCTION.md).

## License

This project is available under the [MIT License](LICENSE).
