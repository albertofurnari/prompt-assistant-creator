import os
import subprocess
import sys

import pytest
from corpus import ASSETS, ROOT, wire


@pytest.fixture(scope="session")
def schema_checks():
    checks = []

    def queue(case, schema, payload, expected=True):
        checks.append((case, schema, payload, expected))

    yield queue
    if checks:
        oracle = os.environ.get("PAC_SCHEMA_ORACLE", sys.executable)
        run = subprocess.run(
            [
                oracle,
                "-I",
                "-B",
                str(ROOT / "tests" / "schema_oracle.py"),
                str(ASSETS / "schemas"),
            ],
            input=wire(checks),
            capture_output=True,
            check=False,
        )
        assert run.returncode == 0, run.stderr.decode()
        assert int(run.stdout) == len(checks)
