"""Deterministic composition and staged offline artifact validation."""

from __future__ import annotations

import re
from hashlib import sha256
from typing import Final

from ._contract import (
    ARTIFACT_CANONICAL_BYTES,
    ARTIFACT_RAW_BYTES,
    BODY_BYTES,
    BUNDLE_FIELDS,
    DECODED_STRING_BYTES_ARTIFACT,
    VERSION,
)
from ._domain import (
    IDENTIFIER,
    VERSION_TOKEN,
    as_list,
    as_object,
    as_string,
    issue,
    require_spec,
    result,
    spec_issues,
    version,
)
from ._framing import render, verify_body
from ._json import decode
from ._models import (
    JSON,
    Failure,
    HardClauseRange,
    PromptArtifact,
    PromptSpec,
    ProvenanceMetadata,
    ValidationResult,
    VersionBundle,
    boundary,
    canonical,
    make,
    wire,
)

_SHAPE: Final = "INVALID_ARTIFACT_SHAPE"
_BUNDLE_NAMES: Final = frozenset(name for name, _ in BUNDLE_FIELDS)
_CURRENT: Final = make(VersionBundle, **dict(BUNDLE_FIELDS))
_PROVENANCE_KEYS: Final = frozenset({"bundle", "spec_digest"})
_ARTIFACT_KEYS: Final = frozenset(
    {
        "schema_version",
        "authority",
        "body",
        "hard_clauses",
        "provenance",
        "body_digest",
        "artifact_digest",
    }
)
_RANGE_KEYS: Final = frozenset({"id", "utf8_byte_start", "utf8_byte_end"})
_DIGEST = re.compile(r"[a-f0-9]{64}")


def _digest(value: bytes) -> str:
    return sha256(value).hexdigest()


def _artifact_digest(data: dict[str, JSON]) -> str:
    return _digest(
        canonical(
            {key: value for key, value in data.items() if key != "artifact_digest"}
        )
    )


def _clause_range(raw: JSON) -> HardClauseRange:
    value = as_object(raw, _RANGE_KEYS, _RANGE_KEYS, _SHAPE)
    clause_id = as_string(value["id"], _SHAPE, IDENTIFIER)
    start, end = value["utf8_byte_start"], value["utf8_byte_end"]
    # SECURITY(shape): bool is an int subclass and is never a range integer.
    if (
        type(start) is not int
        or type(end) is not int
        or not 0 <= start <= BODY_BYTES
        or not 1 <= end <= BODY_BYTES
    ):
        raise Failure(_SHAPE)
    return make(HardClauseRange, id=clause_id, utf8_byte_start=start, utf8_byte_end=end)


def _load_artifact(raw: bytes) -> PromptArtifact:
    value = decode(
        raw, raw_cap=ARTIFACT_RAW_BYTES, value_cap=DECODED_STRING_BYTES_ARTIFACT
    )
    if not isinstance(value, dict):
        raise Failure(_SHAPE)
    version(value, "schema_version", VERSION, "UNSUPPORTED_SCHEMA_VERSION", _SHAPE)
    data = as_object(value, _ARTIFACT_KEYS, _ARTIFACT_KEYS, _SHAPE)
    body = data["body"]
    if data["authority"] != "none" or not isinstance(body, str) or not body:
        raise Failure(_SHAPE)
    entries = as_list(data["hard_clauses"], _SHAPE)
    if not entries:
        raise Failure(_SHAPE)
    ranges = tuple(_clause_range(entry) for entry in entries)
    prov = as_object(data["provenance"], _PROVENANCE_KEYS, _PROVENANCE_KEYS, _SHAPE)
    bundle = as_object(prov["bundle"], _BUNDLE_NAMES, _BUNDLE_NAMES, _SHAPE)
    stamp = make(
        VersionBundle,
        **{
            key: as_string(bundle[key], _SHAPE, VERSION_TOKEN)
            for key, _ in BUNDLE_FIELDS
        },
    )
    artifact = make(
        PromptArtifact,
        schema_version=VERSION,
        authority="none",
        body=body,
        hard_clauses=ranges,
        provenance=make(
            ProvenanceMetadata,
            bundle=stamp,
            spec_digest=as_string(prov["spec_digest"], _SHAPE, _DIGEST),
        ),
        body_digest=as_string(data["body_digest"], _SHAPE, _DIGEST),
        artifact_digest=as_string(data["artifact_digest"], _SHAPE, _DIGEST),
    )
    if len(artifact.canonical_json) > ARTIFACT_CANONICAL_BYTES:
        raise Failure("INPUT_TOO_LARGE")
    return artifact


def _delivery(spec: PromptSpec) -> None:
    require_spec(spec)
    problems = spec_issues(spec, "delivery")
    if problems:
        raise Failure("INVALID_SPEC", issues=problems)


def _compose(spec: PromptSpec) -> PromptArtifact:
    body, inventory = render(spec)
    try:
        verified = verify_body(body)
    except Failure:
        raise Failure("INVALID_ARTIFACT") from None
    if not inventory or inventory != verified:
        raise Failure("INVALID_ARTIFACT")
    provenance = make(
        ProvenanceMetadata, bundle=_CURRENT, spec_digest=_digest(spec.canonical_json)
    )
    data: dict[str, JSON] = {
        "schema_version": VERSION,
        "authority": "none",
        "body": body.decode("utf-8"),
        "hard_clauses": [wire(item) for item in inventory],
        "provenance": wire(provenance),
        "body_digest": _digest(body),
    }
    digest = _artifact_digest(data)
    artifact = make(
        PromptArtifact,
        schema_version=VERSION,
        authority="none",
        body=data["body"],
        hard_clauses=inventory,
        provenance=provenance,
        body_digest=data["body_digest"],
        artifact_digest=digest,
    )
    if len(artifact.canonical_json) > ARTIFACT_CANONICAL_BYTES:
        raise Failure("OUTPUT_LIMIT")
    return artifact


@boundary
def compose(spec: PromptSpec) -> PromptArtifact:
    """Compose a complete deterministic artifact from a delivery-valid spec."""
    _delivery(spec)
    return _compose(spec)


@boundary
def validate_artifact(
    artifact: PromptArtifact | bytes, *, expected_spec: PromptSpec | None = None
) -> ValidationResult:
    """Verify integrity and shape, and optionally re-render the expected source."""
    if type(artifact) not in (bytes, PromptArtifact):
        raise Failure("INVALID_ARGUMENT")
    if expected_spec is not None:
        _delivery(expected_spec)
    value = _load_artifact(artifact) if isinstance(artifact, bytes) else artifact
    stamp = value.provenance.bundle
    if stamp.canonical != _CURRENT.canonical:
        return result(
            "artifact",
            "delivery",
            "none",
            issue("UNSUPPORTED_BUNDLE", ("provenance", "bundle")),
        )
    body = value.body.encode("utf-8")
    mismatch = []
    if _digest(body) != value.body_digest:
        mismatch.append(issue("BODY_DIGEST_MISMATCH", ("body_digest",)))
    if _artifact_digest(wire(value)) != value.artifact_digest:
        mismatch.append(issue("ARTIFACT_DIGEST_MISMATCH", ("artifact_digest",)))
    if mismatch:
        return result("artifact", "delivery", "none", *mismatch)
    if any(
        getattr(stamp, key) != version
        for key, version in BUNDLE_FIELDS
        if key not in {"engine", "template"}
    ):
        return result(
            "artifact",
            "delivery",
            "none",
            issue("UNSUPPORTED_BUNDLE", ("provenance", "bundle")),
        )
    try:
        inventory = verify_body(body)
    except Failure:
        return result(
            "artifact", "delivery", "none", issue("INVALID_FRAMING", ("body",))
        )
    if inventory != value.hard_clauses:
        return result(
            "artifact", "delivery", "none", issue("INVALID_RANGE", ("hard_clauses",))
        )
    if expected_spec is None:
        warnings = (
            ()
            if stamp == _CURRENT
            else (
                issue("BUNDLE_VERSION_MISMATCH", ("provenance", "bundle"), "warning"),
            )
        )
        return result("artifact", "delivery", "artifact_self", *warnings)
    if _digest(expected_spec.canonical_json) != value.provenance.spec_digest:
        return result(
            "artifact",
            "delivery",
            "none",
            issue("SPEC_MISMATCH", ("provenance", "spec_digest")),
        )
    if stamp != _CURRENT:
        return result(
            "artifact",
            "delivery",
            "none",
            issue("BUNDLE_VERSION_MISMATCH", ("provenance", "bundle")),
        )
    if _compose(expected_spec).canonical_json != value.canonical_json:
        return result("artifact", "delivery", "none", issue("RE_RENDER_MISMATCH"))
    return result("artifact", "delivery", "expected_source")
