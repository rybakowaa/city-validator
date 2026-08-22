# Architecture

```text
camera/upload -> Frame -> cheap gate/VLM -> Observation
                                      |
                         temporal grouping + dedup
                                      |
                         geolocation V0/V2 polygon
                                      |
                              Candidate Incident
                                      |
                     YES/NO reputation-weighted votes
                                      |
                              Verified Incident
                          /                    \
                  Merkle audit             Report draft
                                                |
                                      operator submits
                                                |
                                      resolution YES/NO
                                                |
                                            Resolved

verified + resolved incident history -> simulation forecast engine
                                      -> risk zones + probabilities
                                      -> recommended checks per day
```

The database is the system of record. Redis carries frame-analysis jobs. A scheduler captures configured direct snapshot sources. MinIO stores evidence through the S3 API. `IncidentAnchor.sol` is an audit layer, never the primary database; the local pilot deploys it to Anvil.

## Boundaries

- `services/vision.py`: local Ollama vision, deterministic demo or external VLM webhook.
- `services/ingestion.py`: camera snapshots/uploads and evidence storage.
- `services/incidents.py`: temporal persistence and deduplication.
- `services/geolocation.py`: FOV wedge or calibrated homography area.
- `services/consensus.py`: weighted binary consensus and GEM award.
- `services/reporting.py`: PostGIS borough resolver plus dry-run/Open311/webhook submission.
- `services/proofs.py`: canonical hashes, Merkle batches and proofs.
- `services/prediction.py`: history-aware simulation risk zones and service recommendations.

On-site map validation performs a distance check before the answer. `DEVICE`
uses browser GPS; `SIMULATION` moves the demo validator to the incident and is
rejected when `DEMO_MODE=false`.

## Lifecycle

`DETECTED → CANDIDATE → AWAITING_VALIDATION → VERIFIED → REPORTED → ACKNOWLEDGED → CLAIMED_RESOLVED → AWAITING_RESOLUTION_VALIDATION → RESOLVED`

False detections finish in `REJECTED`.
