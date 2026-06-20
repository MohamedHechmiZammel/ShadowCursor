import os
import sys

# Ensure backend/ is on path so imports work from tests/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# Set a dummy DB path so database.py doesn't try to create /data/
os.environ.setdefault("DB_PATH", ":memory:")
os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
