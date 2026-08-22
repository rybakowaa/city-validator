import os


# Keep the automated suite deterministic. Docker Compose exercises the real local
# adapters separately in the integration smoke test.
os.environ["AI_PROVIDER"] = "demo"
os.environ["STORAGE_MODE"] = "local"
os.environ["BLOCKCHAIN_MODE"] = "local"
os.environ.pop("BLOCKCHAIN_RELAYER_URL", None)
