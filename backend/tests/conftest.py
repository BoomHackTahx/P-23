import os

os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("EMBEDDING_PROVIDER", "hash")
os.environ.setdefault("INDEXING_MODE", "sync")
os.environ.setdefault("STORAGE_DIR", "/tmp/p23-test-files")
if os.environ.get("TEST_DATABASE_URL"):
    os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
