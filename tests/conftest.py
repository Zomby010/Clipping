"""Keep API regression tests away from user credentials and persisted jobs."""

import os
from pathlib import Path
import tempfile

import pytest

_test_state = tempfile.TemporaryDirectory(prefix="osc-tests-")
os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["OSC_JOB_STORE_PATH"] = str(Path(_test_state.name) / "jobs.json")
os.environ["OSC_LOG_DIR"] = str(Path(_test_state.name) / "logs")
# The apps' look (light/dark, channel colour): tests use the plain light look, never your saved one.
os.environ["CLIPPING_LOOK_FILE"] = str(Path(_test_state.name) / "look_settings.json")


@pytest.fixture(scope="session", autouse=True)
def cleanup_test_state():
    yield
    from scripts.studio_logging import close_logging
    close_logging()
    _test_state.cleanup()
