"""Renderer and structural verifier for pac-frame/1."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Final

from ._contract import ARRAY_ITEMS, BODY_BYTES, LITERAL_BYTES, PROFILE, VERSION
from ._domain import (
    CONTROLS,
    INDEXED,
    RECORD_TEXT,
    SCALARS,
    SECTIONS,
    spec_from_value,
    spec_issues,
)
from ._models import JSON, Failure, HardClauseRange, PromptSpec, make, wire

PROLOGUE: Final = b"PAC-M1/1\n"
TERMINATOR: Final = b"@END\n"
_HEADER_LIMIT: Final = 96
_HEADER = re.compile(rb"@([A-Za-z0-9_/-]+) ([1-9][0-9]*)")


@dataclass(frozen=True, slots=True)
class _Frame:
    path: str
    value: str
    start: int
    end: int


def _pairs(spec: PromptSpec) -> Iterator[tuple[str, str]]:
    record_text = dict(RECORD_TEXT)
    doc = wire(spec)
    for section in SECTIONS:
        value = doc.get(section)
        if isinstance(value, str):
            yield section, value
        elif section == "scope":
            for side, texts in (
                ("include", spec.scope.include),
                ("exclude", spec.scope.exclude),
            ):
                yield from (
                    (f"scope/{side}/{index}", text) for index, text in enumerate(texts)
                )
        elif isinstance(value, list):
            for index, member in enumerate(value):
                if isinstance(member, str):
                    yield f"{section}/{index}", member
                elif isinstance(member, dict):
                    identifier, text = member["id"], member[record_text[section]]
                    assert isinstance(identifier, str) and isinstance(text, str)
                    middle = f"/{member['kind']}" if section == "constraints" else ""
                    yield f"{section}{middle}/{identifier}", text


def _hard_range(frame: _Frame) -> HardClauseRange:
    return make(
        HardClauseRange,
        id=frame.path.removeprefix("constraints/hard/"),
        utf8_byte_start=frame.start,
        utf8_byte_end=frame.end,
    )


def render(spec: PromptSpec) -> tuple[bytes, tuple[HardClauseRange, ...]]:
    body = bytearray(PROLOGUE)
    inventory: list[HardClauseRange] = []
    for path, literal in _pairs(spec):
        payload = literal.encode("utf-8")
        header = f"@{path} {len(payload)}\n".encode("ascii")
        start = len(body) + len(header)
        end = start + len(payload)
        if end + 1 + len(TERMINATOR) > BODY_BYTES:
            raise Failure("OUTPUT_LIMIT")
        body.extend(header)
        body.extend(payload)
        body.extend(b"\n")
        if path.startswith("constraints/hard/"):
            inventory.append(_hard_range(_Frame(path, literal, start, end)))
    body.extend(TERMINATOR)
    return bytes(body), tuple(inventory)


def _lex(body: bytes) -> list[_Frame]:
    if not body.startswith(PROLOGUE) or not body.endswith(TERMINATOR):
        raise Failure("INVALID_FRAMING")
    at = len(PROLOGUE)
    stop = len(body) - len(TERMINATOR)
    frames: list[_Frame] = []
    # SECURITY(framing): follow only byte-count boundaries, never payload markers.
    while at < stop:
        newline = body.find(b"\n", at, min(at + _HEADER_LIMIT, stop))
        if newline < 0:
            raise Failure("INVALID_FRAMING")
        header = _HEADER.fullmatch(body[at:newline])
        if header is None:
            raise Failure("INVALID_FRAMING")
        path, count = header.groups()
        start = newline + 1
        end = start + int(count)
        if end >= stop or end - start > LITERAL_BYTES or body[end : end + 1] != b"\n":
            raise Failure("INVALID_FRAMING")
        try:
            text = body[start:end].decode("utf-8", "strict")
        except UnicodeDecodeError:
            raise Failure("INVALID_FRAMING") from None
        if CONTROLS.search(text):
            raise Failure("INVALID_FRAMING")
        frames.append(_Frame(path.decode("ascii"), text, start, end))
        at = end + 1
    return frames


def _append(target: dict[str, JSON], key: str, value: JSON) -> None:
    collection = target.setdefault(key, [])
    assert isinstance(collection, list)
    if len(collection) == ARRAY_ITEMS:
        raise Failure("INVALID_FRAMING")
    collection.append(value)


def _projection(frames: list[_Frame]) -> PromptSpec:
    doc: dict[str, JSON] = {"schema_version": VERSION, "profile": PROFILE}
    record_text = dict(RECORD_TEXT)
    scoped: dict[str, JSON] = {}
    for frame in frames:
        section, *parts = frame.path.split("/")
        if not parts and (section in SCALARS or section == "output_format"):
            doc[section] = frame.value
        elif (
            section == "scope"
            and len(parts) == 2
            and parts[0] in ("include", "exclude")
        ):
            _append(scoped, parts[0], frame.value)
        elif section in INDEXED and len(parts) == 1:
            _append(doc, section, frame.value)
        elif section == "constraints" and len(parts) == 2:
            _append(
                doc, section, {"id": parts[1], "kind": parts[0], "clause": frame.value}
            )
        elif section in record_text and section != "constraints" and len(parts) == 1:
            _append(doc, section, {"id": parts[0], record_text[section]: frame.value})
        else:
            raise Failure("INVALID_FRAMING")
    doc["scope"] = scoped
    try:
        spec = spec_from_value(doc)
    except Failure:
        raise Failure("INVALID_FRAMING") from None
    if spec_issues(spec, "delivery") or list(_pairs(spec)) != [
        (frame.path, frame.value) for frame in frames
    ]:
        raise Failure("INVALID_FRAMING")
    return spec


def verify_body(body: bytes) -> tuple[HardClauseRange, ...]:
    frames = _lex(body)
    _projection(frames)
    return tuple(
        _hard_range(frame)
        for frame in frames
        if frame.path.startswith("constraints/hard/")
    )
