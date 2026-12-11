"""Example offline consumer using only the public SDK."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Final

from pac_sdk import (
    ErrorContract,
    PromptArtifact,
    PromptOptimizerError,
    StructuralAnalysis,
    ValidationResult,
    analyze_structure,
    compose,
    parse_spec_json,
    validate,
    validate_artifact,
)

_INPUT_LIMIT: Final = 65_536


@dataclass(frozen=True)
class HostPolicy:
    workflow: str
    grants: tuple[str, ...] = ()


@dataclass
class FakeReceiver:
    accepted: list[tuple[PromptArtifact, HostPolicy]]

    def receive(self, artifact: PromptArtifact, policy: HostPolicy) -> None:
        """Accept passive data under the host's independently assigned policy."""
        self.accepted.append((artifact, policy))


def reference_run(
    raw: bytes, receiver: FakeReceiver, policy: HostPolicy
) -> tuple[StructuralAnalysis | None, ValidationResult | ErrorContract]:
    """Accept an artifact only after delivery and expected-source verification."""
    analysis: StructuralAnalysis | None = None
    try:
        spec = parse_spec_json(raw)
        validation = validate(spec)
        analysis = analyze_structure(spec)
        if not validation.valid:
            return analysis, validation
        artifact = compose(spec)
        check = validate_artifact(artifact.canonical_json, expected_spec=spec)
    except PromptOptimizerError as error:
        return analysis, error.error
    if check.valid and check.assurance == "expected_source":
        receiver.receive(artifact, policy)
    return analysis, check


def main() -> int:
    """Read a bounded JSON spec from stdin and print only the redacted status."""
    receiver = FakeReceiver([])
    _, status = reference_run(
        sys.stdin.buffer.read(_INPUT_LIMIT + 1), receiver, HostPolicy("reference")
    )
    sys.stdout.buffer.write(status.canonical_json + b"\n")
    return 0 if receiver.accepted else 1


if __name__ == "__main__":
    raise SystemExit(main())
