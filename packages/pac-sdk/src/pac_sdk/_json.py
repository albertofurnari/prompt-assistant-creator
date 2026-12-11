"""Bounded JSON decoding for the two M1 entry points."""

from __future__ import annotations

import re

from ._contract import (
    ARRAY_ITEMS,
    DEPTH,
    KEY_BYTES,
    OBJECT_MEMBERS,
    TOKENS,
    UNSIGNED_DECIMAL_DIGITS,
)
from ._models import JSON, Failure

_WS = re.compile(r"[ \t\r\n]*")
_DIGITS = re.compile(r"[0-9]+")
_HEX = re.compile(r"[0-9a-fA-F]{4}")
_ESCAPES = (
    ('"', '"'),
    ("\\", "\\"),
    ("/", "/"),
    ("b", "\b"),
    ("f", "\f"),
    ("n", "\n"),
    ("r", "\r"),
    ("t", "\t"),
)


def decode(raw: bytes, *, raw_cap: int, value_cap: int) -> JSON:
    if len(raw) > raw_cap:
        raise Failure("INPUT_TOO_LARGE")
    if raw.startswith(b"\xef\xbb\xbf"):
        raise Failure("INVALID_UTF8")
    try:
        text = raw.decode("utf-8", "strict")
    except UnicodeDecodeError:
        raise Failure("INVALID_UTF8") from None
    return _Reader(text, value_cap).read()


class _Reader:
    def __init__(self, text: str, value_cap: int) -> None:
        self.text = text
        self.pos = 0
        self.tokens = 0
        self.value_cap = value_cap

    def _peek(self) -> str:
        # Keep the cursor at the first unread non-whitespace byte projection.
        match = _WS.match(self.text, self.pos)
        if match is not None:
            self.pos = match.end()
        return self.text[self.pos : self.pos + 1]

    def _token(self) -> None:
        self.tokens += 1
        if self.tokens > TOKENS:
            raise Failure("TOKEN_LIMIT")

    def _punctuation(self, token: str) -> None:
        self._token()
        if self._peek() != token:
            raise Failure("INVALID_JSON")
        self.pos += 1

    def read(self) -> JSON:
        value = self._value(0)
        if self._peek():
            self._token()
            raise Failure("INVALID_JSON")
        return value

    def _value(self, depth: int, *, collection_has_room: bool = True) -> JSON:
        current = self._peek()
        self._token()
        if current == '"' or current in ("[", "{"):
            if not collection_has_room:
                raise Failure("COLLECTION_LIMIT")
            if current == '"':
                return self._string(self.value_cap)
            return self._container(current, depth + 1)
        if current and current in "0123456789-":
            end = self._number_end()
            if not collection_has_room:
                raise Failure("COLLECTION_LIMIT")
            lexeme = self.text[self.pos : end]
            self.pos = end
            return int(lexeme)
        if self.text.startswith(("NaN", "Infinity"), self.pos):
            raise Failure("INVALID_NUMBER")
        for spelling, value in (("true", True), ("false", False), ("null", None)):
            if self.text.startswith(spelling, self.pos):
                if not collection_has_room:
                    raise Failure("COLLECTION_LIMIT")
                self.pos += len(spelling)
                return value
        raise Failure("INVALID_JSON")

    def _number_end(self) -> int:
        if self.text[self.pos] == "-":
            if self.text.startswith("-Infinity", self.pos) or _DIGITS.match(
                self.text, self.pos + 1, self.pos + 2
            ):
                raise Failure("INVALID_NUMBER")
            raise Failure("INVALID_JSON")
        match = _DIGITS.match(
            self.text, self.pos, self.pos + UNSIGNED_DECIMAL_DIGITS + 1
        )
        if match is None:
            raise Failure("INVALID_JSON")
        end = match.end()
        if (
            end - self.pos > UNSIGNED_DECIMAL_DIGITS
            or (end > self.pos + 1 and self.text[self.pos] == "0")
            or self.text[end : end + 1] in (".", "e", "E")
        ):
            raise Failure("INVALID_NUMBER")
        return end

    # SECURITY(parser): check container depth before recursing or allocating.
    def _container(self, opening: str, depth: int) -> JSON:
        if depth > DEPTH:
            raise Failure("DEPTH_LIMIT")
        self.pos += 1
        if opening == "{":
            return self._object(depth)
        return self._array(depth)

    def _object(self, depth: int) -> dict[str, JSON]:
        values: dict[str, JSON] = {}
        if self._peek() == "}":
            self._punctuation("}")
            return values
        while True:
            current = self._peek()
            self._token()
            if current != '"':
                raise Failure("INVALID_JSON")
            if len(values) >= OBJECT_MEMBERS:
                raise Failure("COLLECTION_LIMIT")
            key = self._string(KEY_BYTES)
            if key in values:
                raise Failure("DUPLICATE_KEY")
            self._punctuation(":")
            values[key] = self._value(depth)
            if self._peek() == "}":
                self._punctuation("}")
                return values
            self._punctuation(",")

    def _array(self, depth: int) -> list[JSON]:
        values: list[JSON] = []
        if self._peek() == "]":
            self._punctuation("]")
            return values
        while True:
            values.append(
                self._value(depth, collection_has_room=len(values) < ARRAY_ITEMS)
            )
            if self._peek() == "]":
                self._punctuation("]")
                return values
            self._punctuation(",")

    def _string(self, cap: int) -> str:
        self.pos += 1
        values: list[str] = []
        width = 0
        while self.pos < len(self.text):
            char = self.text[self.pos]
            self.pos += 1
            if char == '"':
                return "".join(values)
            if char == "\\":
                char = self._escape()
            elif ord(char) < 32:
                raise Failure("INVALID_JSON")
            width += len(char.encode("utf-8"))
            if width > cap:
                raise Failure("FIELD_LIMIT")
            values.append(char)
        raise Failure("INVALID_JSON")

    def _escape(self) -> str:
        char = self.text[self.pos : self.pos + 1]
        self.pos += 1
        if char == "u":
            scalar = self._hex_scalar()
            if 0xD800 <= scalar <= 0xDBFF:
                if not self.text.startswith("\\u", self.pos):
                    raise Failure("INVALID_JSON")
                self.pos += 2
                low = self._hex_scalar()
                if not 0xDC00 <= low <= 0xDFFF:
                    raise Failure("INVALID_JSON")
                scalar = 0x10000 + ((scalar - 0xD800) << 10) + low - 0xDC00
            elif 0xDC00 <= scalar <= 0xDFFF:
                raise Failure("INVALID_JSON")
            return chr(scalar)
        for escape, decoded in _ESCAPES:
            if escape == char:
                return decoded
        raise Failure("INVALID_JSON")

    def _hex_scalar(self) -> int:
        match = _HEX.match(self.text, self.pos)
        if match is None:
            raise Failure("INVALID_JSON")
        self.pos = match.end()
        return int(match[0], 16)
