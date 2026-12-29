"""Check startup isolation in a fresh interpreter, even after test collection."""

import subprocess
import sys
from pathlib import Path


def test_import_has_no_external_effects(tmp_path: Path) -> None:
    script = """
import os
import sys

def guard(event, args):
    if event.startswith("socket."):
        raise AssertionError(f"Network operation during import: {event}")
    if event == "open" and args[0] in (os.environ["AWS_CONFIG_FILE"],
                                       os.environ["AWS_SHARED_CREDENTIALS_FILE"]):
        raise AssertionError("AWS settings accessed during import")

sys.addaudithook(guard)
import aclorf
assert "boto3" not in sys.modules
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=Path(__file__).resolve().parents[1],
        env={
            "HOME": str(tmp_path),
            "AWS_CONFIG_FILE": str(tmp_path / ".aws" / "config"),
            "AWS_SHARED_CREDENTIALS_FILE": str(tmp_path / ".aws" / "credentials"),
        },
        check=True,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.stdout == result.stderr == ""
