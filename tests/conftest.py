"""Test setup.

The database path is read when `app.storage` is imported, so it has to be redirected
before that happens — conftest runs first, which is exactly what it is for. Tests must
never touch the real file: a suite that can destroy data is a suite nobody dares run.
"""

import os
import tempfile
from pathlib import Path

os.environ["EVELYNN_DB"] = str(Path(tempfile.gettempdir()) / "evelynn-lite-tests.db")

import pytest  # noqa: E402

from app import storage  # noqa: E402


@pytest.fixture(autouse=True)
def blank_database():
    """Every test starts from an empty transcript."""
    storage.reset()
    yield
    storage.reset()
