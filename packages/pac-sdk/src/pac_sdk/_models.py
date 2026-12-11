"""Immutable SDK values and the redacted public failure boundary."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import Field, dataclass, fields
from functools import wraps
from inspect import signature
from typing import (
    ClassVar,
    Literal,
    Never,
    ParamSpec,
    Self,
    TypeAlias,
    TypeVar,
    dataclass_transform,
)

from ._contract import MESSAGES

Level: TypeAlias = Literal["draft", "delivery"]
Kind: TypeAlias = Literal["hard", "soft"]
Target: TypeAlias = Literal["spec", "artifact"]
Assurance: TypeAlias = Literal["none", "spec_rules", "artifact_self", "expected_source"]
Path: TypeAlias = tuple[str | int, ...]
JSON: TypeAlias = "str | bool | int | None | list[JSON] | dict[str, JSON]"


def canonical(value: JSON) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


class _Value:
    __slots__ = ()
    __dataclass_fields__: ClassVar[dict[str, Field[object]]]

    # SECURITY(domain): construction is confined to checked SDK entry points.
    def __new__(cls) -> Self:
        raise TypeError("SDK values are emitted by PAC operations")

    def __copy__(self) -> Self:
        return self

    def __deepcopy__(self, memo: dict[int, object]) -> Self:
        return self

    def __reduce__(self) -> Never:
        raise TypeError("Use the canonical JSON representation")

    def _reject_state(self, state: object) -> Never:
        raise TypeError("Use the bounded JSON boundary")

    @property
    def canonical_json(self) -> bytes:
        """Return the canonical wire representation of this value."""
        return canonical(wire(self))


V = TypeVar("V", bound=_Value)


_STATE_METHOD = "__setstate__"


@dataclass_transform(frozen_default=True)
def _record(cls: type[V]) -> type[V]:
    # SECURITY(domain): do not let dataclasses synthesize a writable state loader.
    setattr(cls, _STATE_METHOD, _Value._reject_state)
    return dataclass(frozen=True, slots=True, init=False)(cls)


def make(cls: type[V], **values: object) -> V:
    instance = object.__new__(cls)
    for name in values:
        object.__setattr__(instance, name, values[name])
    return instance


def wire(value: _Value) -> dict[str, JSON]:
    record: dict[str, JSON] = {}
    for field in fields(value):
        value_at_field: object = getattr(value, field.name)
        if value_at_field is not None:
            record[field.name] = _wire_value(value_at_field)
    return record


def _wire_value(value: object) -> JSON:
    if isinstance(value, _Value):
        return wire(value)
    if isinstance(value, tuple):
        return [_wire_value(item) for item in value]
    if isinstance(value, str | bool | int):
        return value
    raise TypeError("Invalid SDK value")


@_record
class PromptSection(_Value):
    """Metadata for one nonempty section."""

    name: str
    entries: int


@_record
class PromptScope(_Value):
    include: tuple[str, ...]
    exclude: tuple[str, ...]


@_record
class PromptConstraint(_Value):
    id: str
    kind: Kind
    clause: str


PromptConstraints: TypeAlias = tuple[PromptConstraint, ...]


@_record
class DescribedItem(_Value):
    id: str
    description: str


@_record
class NormativeReference(_Value):
    id: str
    reference: str


@_record
class QualityGate(_Value):
    id: str
    criterion: str


@_record
class PromptSpec(_Value):
    """A normalized, transitively immutable specification."""

    schema_version: str
    profile: str
    intent: str | None
    role: str | None
    objective: str | None
    scope: PromptScope
    context: str | None
    audience: str | None
    key_points: tuple[str, ...]
    inputs: tuple[DescribedItem, ...]
    normative_references: tuple[NormativeReference, ...]
    preconditions: tuple[str, ...]
    constraints: PromptConstraints
    deliverables: tuple[DescribedItem, ...]
    quality_gates: tuple[QualityGate, ...]
    postconditions: tuple[str, ...]
    stop_conditions: tuple[str, ...]
    output_format: Literal["plain_text"]


@_record
class VersionBundle(_Value):
    spec_schema: str
    artifact_schema: str
    profile: str
    engine: str
    template: str
    rules: str
    config: str
    canonical: str
    framing: str


@_record
class ProvenanceMetadata(_Value):
    bundle: VersionBundle
    spec_digest: str


@_record
class HardClauseRange(_Value):
    id: str
    utf8_byte_start: int
    utf8_byte_end: int


@_record
class PromptArtifact(_Value):
    """A framed body and its declared provenance."""

    schema_version: str
    authority: Literal["none"]
    body: str
    hard_clauses: tuple[HardClauseRange, ...]
    provenance: ProvenanceMetadata
    body_digest: str
    artifact_digest: str


@_record
class ValidationIssue(_Value):
    code: str
    severity: Literal["error", "warning"]
    path: Path


@_record
class ValidationResult(_Value):
    schema_version: str
    target: Target
    level: Level
    valid: bool
    assurance: Assurance
    issues: tuple[ValidationIssue, ...]


@_record
class StructuralAnalysis(_Value):
    schema_version: str
    profile: str
    sections: tuple[PromptSection, ...]
    validation: ValidationResult


@_record
class ErrorContract(_Value):
    schema_version: str
    code: str
    path: Path
    issues: tuple[ValidationIssue, ...]


class PromptOptimizerError(Exception):
    """A failure carrying only the redacted PAC error DTO."""

    __slots__ = ("_error",)

    def __init__(self, error: ErrorContract) -> None:
        self._error = error
        super().__init__(f"{error.code}: {MESSAGES[error.code]}")

    @property
    def error(self) -> ErrorContract:
        """Return the public error DTO."""
        return self._error


class Failure(Exception):
    def __init__(
        self, code: str, path: Path = (), issues: tuple[ValidationIssue, ...] = ()
    ) -> None:
        self.error = make(
            ErrorContract, schema_version="1.0.0", code=code, path=path, issues=issues
        )


P = ParamSpec("P")
R = TypeVar("R")


def boundary(operation: Callable[P, R]) -> Callable[P, R]:
    parameters = signature(operation)

    @wraps(operation)
    def run(*args: P.args, **kwargs: P.kwargs) -> R:
        try:
            try:
                parameters.bind(*args, **kwargs)
            except TypeError:
                raise Failure("INVALID_ARGUMENT") from None
            return operation(*args, **kwargs)
        except Failure as failure:
            error = failure.error
        except Exception:
            error = Failure("INTERNAL_ERROR").error
        # SECURITY(redaction): the managed SDK exception is out of scope here.
        raise PromptOptimizerError(error) from None

    return run
