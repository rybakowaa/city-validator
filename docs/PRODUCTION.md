# Production integrations

The local pilot is intentionally credential-free. It already runs MapLibre/OpenStreetMap, Ollama/Gemma 3, Redis, MinIO, official ONS borough boundaries and a local Anvil chain. The following boundaries require real agreements or credentials before a public deployment:

1. Configure licensed direct snapshot URLs or authenticated fleet uploads. YouTube/player pages are not image endpoints and must not be scraped.
2. Keep `AI_PROVIDER=ollama` for a private local pilot, or set `AI_PROVIDER=webhook` for an approved hosted VLM. Build a labelled evaluation set before automatic reporting.
3. Replace the development MinIO credentials and public-read bucket with private object storage plus short-lived signed URLs.
4. Refresh authoritative ONS borough polygons on release updates and map every category/borough to an agreed council service code.
5. Keep report submission operator-confirmed until measured precision reaches the agreed threshold.
6. Replace Anvil and its public development key with a chosen EVM L2, funded signer, secret manager and production relayer; do not put personal data on-chain.
7. Calibrate each fixed camera with at least four pixel/location control points for Geolocation V2.
8. Replace OpenStreetMap's community tile endpoint with a hosted or self-hosted tile service before significant traffic; retain attribution and follow the tile policy.
9. Configure `REPORTING_MODE=open311` or `webhook` only after the receiving authority authorises submissions. Configure the reward fulfilment webhook only after a partner contract and abuse controls exist.

The `webhook` VLM response must be:

```json
{"detected":true,"category":"WASTE","subcategory":"ILLEGAL_DUMPING","confidence":0.88,"bbox":[0.53,0.61,0.76,0.89],"model":"provider-model"}
```
