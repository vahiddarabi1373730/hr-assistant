"""Local browser server bound only to the disposable migrated hr_test database."""

import os
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
os.chdir(root / "backend")
sys.path.insert(0, str(root / "backend"))

# Test settings are loaded before the application; never load development settings first.
from tests.conftest import fastapi_app  # noqa: E402
import uvicorn  # noqa: E402

uvicorn.run(fastapi_app, host="127.0.0.1", port=8192, lifespan="off")
