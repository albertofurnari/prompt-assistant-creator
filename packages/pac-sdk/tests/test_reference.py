import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest
from corpus import INDEPENDENT, ROOT, SF, raw_input, wire
from pac_sdk import ErrorContract, ValidationResult

SCRIPT = ROOT / "examples" / "reference_consumer" / "run.py"


@pytest.fixture
def runner(monkeypatch):
    spec = importlib.util.spec_from_file_location("pac_reference", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("row", SF, ids=lambda c: c["id"])
def test_reference_sf(row, runner):
    receiver = runner.FakeReceiver([])
    policy = runner.HostPolicy("review", ())
    analysis, status = runner.reference_run(raw_input(row["input"]), receiver, policy)
    if row["expected"]["delivery_valid"]:
        assert (
            isinstance(status, ValidationResult)
            and status.assurance == "expected_source"
        )
        assert analysis is not None and analysis.validation.valid
        assert len(receiver.accepted) == 1
        artifact, observed_policy = receiver.accepted[0]
        assert artifact.body and artifact.authority == "none"
        assert observed_policy == policy and observed_policy.grants == ()
        if row["id"] == "SF-M1-05":
            references = row["input"]["normative_references"]
            occurrences = [
                artifact.body.index(f"@normative_references/{ref['id']} ")
                for ref in references
            ]
            assert occurrences == sorted(occurrences)
    else:
        assert not receiver.accepted
        if row["expected"]["schema_valid"]:
            assert analysis is not None
            assert isinstance(status, ValidationResult)
            assert [i.code for i in status.issues] == row["expected"]["codes"][:-1]
        else:
            assert analysis is None
            assert isinstance(status, ErrorContract)
            assert [status.code] == row["expected"]["codes"]


@pytest.mark.parametrize(
    "row", INDEPENDENT["workflow_coverage_samples"], ids=lambda c: c["workflow"]
)
def test_reference_workflows(row, runner):
    receiver = runner.FakeReceiver([])
    policy = runner.HostPolicy(row["workflow"])
    analysis, status = runner.reference_run(wire(row["spec"]), receiver, policy)
    assert analysis is not None and analysis.validation.valid
    assert status.valid and status.assurance == "expected_source"
    assert receiver.accepted[0][1] == policy
    assert receiver.accepted[0][0].authority == "none"


def test_reference_cli_and_input_acquisition(tmp_path):
    result = subprocess.run(
        [sys.executable, "-B", str(SCRIPT)],
        input=wire(SF[0]["input"]),
        capture_output=True,
        check=True,
        cwd=tmp_path,
    )
    assert json.loads(result.stdout)["assurance"] == "expected_source"
    result = subprocess.run(
        [sys.executable, "-B", str(SCRIPT)],
        input=b" " * 70_000,
        capture_output=True,
        check=False,
        cwd=tmp_path,
    )
    assert result.returncode == 1
    assert json.loads(result.stdout)["code"] == "INPUT_TOO_LARGE"
    assert not result.stderr


def test_installed_public_import_and_no_implicit_access(tmp_path):
    program = """
import importlib.metadata as md
import importlib.util as iu
import pathlib, sys
import os

def deny(*args, **kwargs):
    raise AssertionError("environment access")
def on_audit(event, args):
    if event.startswith("socket.") or event in ("subprocess.Popen", "os.system"):
        raise AssertionError(event)
    if guarded and event == "open":
        raise AssertionError("file access")
    if event == "import":
        head = args[0].split(".", 1)[0]
        if head in ("prompt_optimizer", "openai", "google", "httpx", "requests", "dotenv"):
            raise AssertionError(head)
raw = sys.stdin.buffer.read()
guarded = False
sys.addaudithook(on_audit)
old_getitem = type(os.environ).__getitem__
old_getenv = os.getenv
os.getenv = deny
type(os.environ).__getitem__ = deny
try:
    import pac_sdk
    for name in pac_sdk.__all__:
        getattr(pac_sdk, name)
    guarded = True
    spec = pac_sdk.parse_spec_json(raw)
    artifact = pac_sdk.compose(spec)
    assert pac_sdk.analyze_structure(spec).validation.valid
    assert pac_sdk.validate(spec).valid
    assert pac_sdk.validate_artifact(artifact.canonical_json, expected_spec=spec).assurance == "expected_source"
finally:
    guarded = False
    type(os.environ).__getitem__ = old_getitem
    os.getenv = old_getenv
entry = pathlib.Path(pac_sdk.__file__).resolve()
assert entry.with_name("py.typed").is_file()
assert iu.find_spec("prompt_optimizer") is None
try:
    distribution = md.distribution("pac-sdk")
except md.PackageNotFoundError:
    print("SOURCE_TEST", entry)
else:
    assert entry.is_relative_to(pathlib.Path(sys.prefix))
    assert not distribution.requires
    assert not distribution.entry_points
    assert distribution.read_text("direct_url.json") is not None
    print("WHEEL_TEST", entry)
"""
    completed = subprocess.run(
        [sys.executable, "-B", "-c", program],
        cwd=tmp_path,
        input=wire(SF[0]["input"]),
        capture_output=True,
        check=True,
    )
    assert completed.stdout.startswith((b"WHEEL_TEST ", b"SOURCE_TEST "))
    assert (
        Path(completed.stdout.decode().split(maxsplit=1)[1].strip()).name
        == "__init__.py"
    )
