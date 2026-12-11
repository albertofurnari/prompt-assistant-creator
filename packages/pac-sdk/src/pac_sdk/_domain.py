"""Specification boundary, validation rules and structural inventory."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Final, Literal, TypeVar
from unicodedata import ucd_3_2_0

from ._contract import (
    ARRAY_ITEMS,
    DECODED_STRING_BYTES_SPEC,
    ISSUES,
    LITERAL_BYTES,
    PROFILE,
    SPEC_CANONICAL_BYTES,
    SPEC_LITERAL_TOTAL_BYTES,
    SPEC_RAW_BYTES,
    VERSION,
)
from ._json import decode
from ._models import (
    JSON,
    Assurance,
    DescribedItem,
    Failure,
    Level,
    NormativeReference,
    Path,
    PromptConstraint,
    PromptScope,
    PromptSection,
    PromptSpec,
    QualityGate,
    StructuralAnalysis,
    Target,
    ValidationIssue,
    ValidationResult,
    boundary,
    make,
    wire,
)

SECTIONS: Final = (
    "intent",
    "role",
    "objective",
    "scope",
    "context",
    "audience",
    "key_points",
    "inputs",
    "normative_references",
    "preconditions",
    "constraints",
    "deliverables",
    "quality_gates",
    "postconditions",
    "stop_conditions",
    "output_format",
)
SCALARS: Final = frozenset({"intent", "role", "objective", "context", "audience"})
INDEXED: Final = frozenset(
    {"key_points", "preconditions", "postconditions", "stop_conditions"}
)
RECORD_TEXT: Final = (
    ("inputs", "description"),
    ("normative_references", "reference"),
    ("constraints", "clause"),
    ("deliverables", "description"),
    ("quality_gates", "criterion"),
)
IDENTIFIER = re.compile(r"[A-Z][A-Z0-9_-]{0,31}")
VERSION_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,31}")
CONTROLS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\ud800-\udfff]")
_SCOPE_SPACE = re.compile(r"[ \t\n]+")
_ASCII_LOWER = bytes.maketrans(
    b"ABCDEFGHIJKLMNOPQRSTUVWXYZ", b"abcdefghijklmnopqrstuvwxyz"
)
_BLANK: Final = " \t\n"

Record = TypeVar(
    "Record", PromptConstraint, DescribedItem, NormativeReference, QualityGate
)


def as_object(
    value: JSON, allowed: frozenset[str], required: frozenset[str], shape: str
) -> dict[str, JSON]:
    if not isinstance(value, dict) or value.keys() - allowed or required - value.keys():
        raise Failure(shape)
    return value


def as_list(value: JSON, shape: str) -> list[JSON]:
    if not isinstance(value, list) or len(value) > ARRAY_ITEMS:
        raise Failure(shape)
    return value


def as_string(value: JSON, shape: str, pattern: re.Pattern[str]) -> str:
    if not isinstance(value, str) or pattern.fullmatch(value) is None:
        raise Failure(shape)
    return value


def version(
    data: dict[str, JSON], key: str, supported: str, code: str, shape: str
) -> None:
    if as_string(data.get(key), shape, VERSION_TOKEN) != supported:
        raise Failure(code)


_SPEC_SHAPE: Final = "INVALID_SPEC_SHAPE"
_SPEC_REQUIRED: Final = frozenset({"schema_version", "profile"})
_SPEC_ALLOWED: Final = frozenset(SECTIONS) | _SPEC_REQUIRED
_SCOPE_KEYS: Final = frozenset({"include", "exclude"})


class _SpecDecoder:
    def __init__(self) -> None:
        self.literal_bytes = 0

    def _literal(self, value: JSON) -> str:
        if not isinstance(value, str) or not value:
            raise Failure(_SPEC_SHAPE)
        literal = value.replace("\r\n", "\n")
        if CONTROLS.search(literal):
            raise Failure(_SPEC_SHAPE)
        size = len(literal.encode("utf-8"))
        if size > LITERAL_BYTES:
            raise Failure("FIELD_LIMIT")
        self.literal_bytes += size
        return literal

    def _optional(self, obj: dict[str, JSON], name: str) -> str | None:
        return self._literal(obj[name]) if name in obj else None

    def _texts(self, obj: dict[str, JSON], name: str) -> tuple[str, ...]:
        return tuple(
            self._literal(item) for item in as_list(obj.get(name, []), _SPEC_SHAPE)
        )

    def _records(
        self, obj: dict[str, JSON], name: str, field: str, record: type[Record]
    ) -> tuple[Record, ...]:
        keys = frozenset(
            {"id", field, "kind"} if name == "constraints" else {"id", field}
        )
        items: list[Record] = []
        for raw in as_list(obj.get(name, []), _SPEC_SHAPE):
            entry = as_object(raw, keys, keys, _SPEC_SHAPE)
            identifier = as_string(entry["id"], _SPEC_SHAPE, IDENTIFIER)
            properties = {"id": identifier, field: self._literal(entry[field])}
            if name == "constraints":
                kind = entry["kind"]
                if kind not in ("hard", "soft"):
                    raise Failure(_SPEC_SHAPE)
                assert isinstance(kind, str)
                properties["kind"] = kind
            items.append(make(record, **properties))
        if name == "constraints":
            items.sort(key=lambda item: item.id)
        return tuple(items)

    def convert(self, value: JSON) -> PromptSpec:
        if not isinstance(value, dict):
            raise Failure(_SPEC_SHAPE)
        version(
            value, "schema_version", VERSION, "UNSUPPORTED_SCHEMA_VERSION", _SPEC_SHAPE
        )
        version(value, "profile", PROFILE, "UNSUPPORTED_PROFILE", _SPEC_SHAPE)
        obj = as_object(value, _SPEC_ALLOWED, _SPEC_REQUIRED, _SPEC_SHAPE)
        if obj.get("output_format", "plain_text") != "plain_text":
            raise Failure(_SPEC_SHAPE)
        scope = as_object(obj.get("scope", {}), _SCOPE_KEYS, frozenset(), _SPEC_SHAPE)
        spec = make(
            PromptSpec,
            schema_version=VERSION,
            profile=PROFILE,
            intent=self._optional(obj, "intent"),
            role=self._optional(obj, "role"),
            objective=self._optional(obj, "objective"),
            scope=make(
                PromptScope,
                include=self._texts(scope, "include"),
                exclude=self._texts(scope, "exclude"),
            ),
            context=self._optional(obj, "context"),
            audience=self._optional(obj, "audience"),
            key_points=self._texts(obj, "key_points"),
            inputs=self._records(obj, "inputs", "description", DescribedItem),
            normative_references=self._records(
                obj, "normative_references", "reference", NormativeReference
            ),
            preconditions=self._texts(obj, "preconditions"),
            constraints=self._records(obj, "constraints", "clause", PromptConstraint),
            deliverables=self._records(
                obj, "deliverables", "description", DescribedItem
            ),
            quality_gates=self._records(obj, "quality_gates", "criterion", QualityGate),
            postconditions=self._texts(obj, "postconditions"),
            stop_conditions=self._texts(obj, "stop_conditions"),
            output_format="plain_text",
        )
        if self.literal_bytes > SPEC_LITERAL_TOTAL_BYTES:
            raise Failure("FIELD_LIMIT")
        if len(spec.canonical_json) > SPEC_CANONICAL_BYTES:
            raise Failure("INPUT_TOO_LARGE")
        return spec


def spec_from_value(value: JSON) -> PromptSpec:
    return _SpecDecoder().convert(value)


@boundary
def parse_spec_json(raw: bytes, *, max_input_bytes: int = SPEC_RAW_BYTES) -> PromptSpec:
    """Parse bounded UTF-8 bytes into an immutable engineering mandate."""
    if type(raw) is not bytes or type(max_input_bytes) is not int:
        raise Failure("INVALID_ARGUMENT")
    if not 1 <= max_input_bytes <= SPEC_RAW_BYTES:
        raise Failure("INVALID_ARGUMENT")
    return spec_from_value(
        decode(raw, raw_cap=max_input_bytes, value_cap=DECODED_STRING_BYTES_SPEC)
    )


def require_spec(spec: PromptSpec) -> None:
    if type(spec) is not PromptSpec:
        raise Failure("INVALID_ARGUMENT")


def require_level(level: Level) -> None:
    if type(level) is not str or level not in ("draft", "delivery"):
        raise Failure("INVALID_ARGUMENT")


def scope_key(text: str) -> str:
    """Calculate the comparison key while preserving the original literal."""
    normalized = _SCOPE_SPACE.sub(" ", ucd_3_2_0.normalize("NFC", text)).strip(" ")
    return normalized.encode("utf-8").translate(_ASCII_LOWER).decode("utf-8")


def issue(
    code: str, path: Path = (), severity: Literal["error", "warning"] = "error"
) -> ValidationIssue:
    return make(ValidationIssue, code=code, severity=severity, path=path)


def _missing(spec: PromptSpec) -> Iterator[ValidationIssue]:
    for path, present in (
        (("role",), spec.role is not None),
        (("objective",), spec.objective is not None),
        (("scope", "include"), bool(spec.scope.include)),
        (("constraints",), any(item.kind == "hard" for item in spec.constraints)),
        (("deliverables",), bool(spec.deliverables)),
        (("quality_gates",), bool(spec.quality_gates)),
    ):
        if not present:
            yield issue("REQUIRED_FIELD", path)


def _scope_issues(spec: PromptSpec) -> Iterator[ValidationIssue]:
    include_keys: set[str] = set()
    for side, entries in (
        ("include", spec.scope.include),
        ("exclude", spec.scope.exclude),
    ):
        seen: set[str] = set()
        for index, value in enumerate(entries):
            path = ("scope", side, index)
            key = scope_key(value)
            if not value.strip(_BLANK):
                yield issue("EMPTY_TEXT", path)
            if key in seen:
                yield issue("DUPLICATE_SCOPE_ENTRY", path)
            if key in include_keys:
                yield issue("SCOPE_CONFLICT", path)
            seen.add(key)
        if side == "include":
            include_keys = seen


def _text_issues(spec: PromptSpec) -> Iterator[ValidationIssue]:
    document = wire(spec)
    text_fields = dict(RECORD_TEXT)
    for name in SECTIONS:
        if name == "scope":
            yield from _scope_issues(spec)
            continue
        value = document.get(name)
        if isinstance(value, str) and not value.strip(_BLANK):
            yield issue("EMPTY_TEXT", (name,))
        if not isinstance(value, list):
            continue
        seen: set[str] = set()
        for index, entry in enumerate(value):
            if isinstance(entry, str) and not entry.strip(_BLANK):
                yield issue("EMPTY_TEXT", (name, index))
            if isinstance(entry, dict):
                field = text_fields[name]
                literal, identifier = entry[field], entry["id"]
                assert isinstance(literal, str) and isinstance(identifier, str)
                if not literal.strip(_BLANK):
                    yield issue("EMPTY_TEXT", (name, index, field))
                if identifier in seen:
                    yield issue("DUPLICATE_ID", (name, index, "id"))
                seen.add(identifier)


def spec_issues(spec: PromptSpec, level: Level) -> tuple[ValidationIssue, ...]:
    def ordered() -> Iterator[ValidationIssue]:
        if level == "delivery":
            yield from _missing(spec)
        yield from _text_issues(spec)

    found: list[ValidationIssue] = []
    for problem in ordered():
        if len(found) == ISSUES:
            found[-1] = issue("ISSUE_LIMIT")
            break
        found.append(problem)
    return tuple(found)


def result(
    target: Target, level: Level, assurance: Assurance, *issues: ValidationIssue
) -> ValidationResult:
    return make(
        ValidationResult,
        schema_version=VERSION,
        target=target,
        level=level,
        valid=assurance != "none",
        assurance=assurance,
        issues=issues,
    )


def _validate(spec: PromptSpec, level: Level) -> ValidationResult:
    require_spec(spec)
    require_level(level)
    problems = spec_issues(spec, level)
    return result("spec", level, "none" if problems else "spec_rules", *problems)


@boundary
def validate(spec: PromptSpec, *, level: Level = "delivery") -> ValidationResult:
    """Validate the structure and declared constraints of a PAC specification."""
    return _validate(spec, level)


@boundary
def analyze_structure(
    spec: PromptSpec, *, level: Level = "delivery"
) -> StructuralAnalysis:
    """Return ordered section counts and validation diagnostics."""
    validation = _validate(spec, level)
    document = wire(spec)
    sections: list[PromptSection] = []
    for name in SECTIONS:
        value = document.get(name)
        if name == "scope":
            count = len(spec.scope.include) + len(spec.scope.exclude)
        elif isinstance(value, list):
            count = len(value)
        else:
            count = int(value is not None)
        if count:
            sections.append(make(PromptSection, name=name, entries=count))
    return make(
        StructuralAnalysis,
        schema_version=VERSION,
        profile=PROFILE,
        sections=tuple(sections),
        validation=validation,
    )
