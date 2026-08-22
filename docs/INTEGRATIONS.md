# Integration status

`GET /system/integrations` is the machine-readable readiness check.

## Active locally

- MapLibre GL JS with an attributed OpenStreetMap raster base map.
- PostgreSQL/PostGIS, including official ONS December 2025 London borough polygons.
- MinIO S3 evidence storage with SHA-256 evidence hashes.
- Redis analysis queue and recurring camera scheduler.
- Ollama with the image-capable `gemma3:4b` model. `POST /cameras/{id}/scan`
  stores a photo, runs Gemma, returns its normalized bounding box and projects
  the detection onto the map using the registered camera geometry.
- Solidity `IncidentAnchor` deployed to Anvil with a transaction relayer.
- Open311 and generic reporting webhook adapters, defaulting to safe dry-run.
- Reward fulfilment webhook adapter, defaulting to mock fulfilment.
- On-site validation check-in and a clearly labelled history-aware prediction simulation.
- Two non-TfL public London feeds are registered for the local demo: the official
  Abbey Road/EarthCam view and the Darlington Hotel Sussex Gardens webcam. Current
  frames produced two `AWAITING_VALIDATION` incidents and remain visually labelled
  as public-camera evidence in the UI.

## Credentials or agreements still required

- Written reuse/retention permission for each public live feed before a production
  deployment; the current connections are demonstration integrations of publicly
  viewable webcams, not a blanket redistribution licence.
- Council/Open311 endpoint, service-code mapping, API key and permission to submit.
- Real reward partners and fulfilment credentials.
- A production tile provider or self-hosted tiles for substantial traffic.
- A funded production EVM signer/RPC if public anchoring is required.

Do not enable external reporting or reward fulfilment merely because an endpoint is technically reachable. Both are intentional operator-controlled boundaries.
