"""Fixture loading and independent wire mutation helpers."""

import copy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "contracts"


def load(name):
    return json.loads((ASSETS / "fixtures" / name).read_bytes())


def schema(name):
    return json.loads((ASSETS / "schemas" / name).read_bytes())


def wire(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def rehash(artifact):
    artifact["body_digest"] = digest(artifact["body"].encode())
    artifact["artifact_digest"] = digest(
        wire({k: v for k, v in artifact.items() if k != "artifact_digest"})
    )


def parse_frames(body):
    data = body.encode()
    assert data.startswith(b"PAC-M1/1\n")
    at = len(b"PAC-M1/1\n")
    frames = []
    while data[at:] != b"@END\n":
        header, _, _ = data[at:].partition(b"\n")
        path, count = header[1:].split()
        at += len(header) + 1
        end = at + int(count)
        assert data[end : end + 1] == b"\n"
        frames.append((path.decode(), data[at:end], at, end))
        at = end + 1
    return frames


def mutate_frames(artifact, edits):
    """Edit a frozen body by frame path without depending on the SDK renderer."""
    frames = parse_frames(artifact["body"])
    data = bytearray(b"PAC-M1/1\n")
    inventory = []
    for path, payload, _, _ in frames:
        if path.startswith("deliverables/") and "no_deliverable" in edits:
            continue
        if path == "role" and "blank_role" in edits:
            payload = b"   \t\n  "
        if path == "objective" and "alt_body_same_bundle" in edits:
            payload = b"Changed objective"
        data.extend(f"@{path} {len(payload)}\n".encode())
        start = len(data)
        data.extend(payload)
        if path.startswith("constraints/hard/"):
            inventory.append(
                {
                    "id": path.split("/")[-1],
                    "utf8_byte_start": start,
                    "utf8_byte_end": len(data),
                }
            )
        data.extend(b"\n")
        if path == "scope/include/0" and "conflicting_scope" in edits:
            data.extend(f"@scope/exclude/0 {len(payload)}\n".encode() + payload + b"\n")
    if "nul_frame" in edits or "cr_in_payload" in edits:
        # Keep the byte count coherent and place the forbidden scalar in role.
        at = data.index(b"@role ")
        start = data.index(b"\n", at) + 1
        data[start] = 0 if "nul_frame" in edits else 13
    data.extend(b"@END\n")
    if "bad_terminal" in edits:
        data.extend(b"X")
    artifact["body"] = data.decode()
    artifact["hard_clauses"] = inventory


SF = load("software-factory.json")
SF_BY_ID = {case["id"]: case["input"] for case in SF}
VECTORS = load("artifact-vectors.json")
OVERLAY = {
    row["vector"]: row for row in load("revision-results.json")["fixture_overlay"]
}
INDEPENDENT = load("independent_cases.json")
RETEST = load("retest_cases.json")
ADJ = load("revision-cases.json")


def expected_artifact(vector):
    """Use frozen 1.0.0 bytes and the independently retested 1.0.1 digest."""
    artifact = copy.deepcopy(vector["artifact"])
    artifact["provenance"]["bundle"] = schema("m1-bundle.json")
    artifact["artifact_digest"] = OVERLAY[vector["id"]]["candidate_artifact_digest"]
    return artifact


def raw_input(src):
    if "raw_utf8" in src:
        return src["raw_utf8"].encode()
    if "raw_hex" in src:
        return bytes.fromhex(src["raw_hex"])
    if "raw_recipe" in src:
        return (
            b" " * src["raw_recipe"]["prefix_spaces"]
            + src["raw_recipe"]["suffix"].encode()
        )
    if "recipe" in src:
        recipe = src["recipe"]
        if "nested_arrays" in recipe:
            n = recipe["nested_arrays"]
            return b"[" * n + b"]" * n
        if "repeat_text" in recipe:
            return wire({recipe["field"]: recipe["repeat_text"] * recipe["count"]})
        if "array_field" in recipe:
            return wire({recipe["array_field"]: ["x"] * recipe["items"]})
        return wire(
            [[recipe["literal"]] * recipe["matrix_columns"]] * recipe["matrix_rows"]
        )
    if src.get("kind") == "raw_recipe":
        raise ValueError("Unrecognized recipe")
    return wire(src)


def ib10():
    return {
        "schema_version": "1.0.0",
        "profile": "engineering_mandate/1",
        **{
            k: '"' * 2000
            for k in ("role", "objective", "intent", "context", "audience")
        },
        "scope": {"include": ['"' * 2000] * 10},
        "constraints": [{"id": "C01", "kind": "hard", "clause": '"' * 2000}],
        "deliverables": [{"id": "D01", "description": '"' * 550}],
        "quality_gates": [{"id": "Q01", "criterion": "ok"}],
    }
