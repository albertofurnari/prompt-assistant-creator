import copy
import json
import logging
from dataclasses import FrozenInstanceError, replace

import pytest
from corpus import ADJ, INDEPENDENT, SF_BY_ID, ib10, load, raw_input, wire
from hypothesis import given, settings
from hypothesis import strategies as st
from pac_sdk import (
    PromptArtifact,
    PromptOptimizerError,
    PromptSpec,
    analyze_structure,
    compose,
    parse_spec_json,
    validate,
    validate_artifact,
)

SF_VALID = SF_BY_ID["SF-M1-01"]
DRAFT = {"schema_version": "1.0.0", "profile": "engineering_mandate/1"}


@pytest.mark.parametrize("case", load("boundary-cases.json"), ids=lambda c: c["id"])
def test_boundary_cases(case, caplog):
    with pytest.raises(PromptOptimizerError) as caught:
        parse_spec_json(raw_input(case["input"]))
    error = caught.value
    assert json.loads(error.error.canonical_json) == case["expected_error"]
    assert error.__context__ is error.__cause__ is None
    views = (
        str(error),
        repr(error),
        repr(error.args),
        error.error.canonical_json.decode(),
        caplog.text,
    )
    for forbidden in case["forbidden_public_fragments"]:
        assert all(forbidden not in item for item in views)


@pytest.mark.parametrize(
    "case", INDEPENDENT["independent_boundary_cases"], ids=lambda c: c["id"]
)
def test_independent_boundary(case):
    if case["id"] == "IB-08":
        spec = parse_spec_json(wire(DRAFT)[:-1] + b"," + case["raw_ascii"].encode()[1:])
        assert spec.intent == "😀"
        assert len(spec.intent.encode()) == case["expected_decoded_utf8_bytes"]
        return
    if case["id"] == "IB-09":
        raw = wire({"a" * case["key_len_bytes"]: "x"})
    elif case["id"] == "IB-10":
        raw = wire(ib10())
        assert len(raw) == ADJ["unicode_and_boundary"]["IB-10"]["raw_bytes"]
    else:
        raw = case["raw_ascii"].encode()
    with pytest.raises(PromptOptimizerError) as caught:
        parse_spec_json(raw)
    assert caught.value.error.code == case["expected_code"]


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        (b'""', "INVALID_SPEC_SHAPE"),
        (b"[]", "INVALID_SPEC_SHAPE"),
        (b"", "INVALID_JSON"),
        (b'{"role":"a\\x00"}', "INVALID_JSON"),
        (b'{"role":"a\x00"}', "INVALID_JSON"),
        (b'{"role":"\\uD800\\u0041"}', "INVALID_JSON"),
        (b'{"role":"\\uZZZZ"}', "INVALID_JSON"),
        (b'{"role":"\xed\xa0\x80"}', "INVALID_UTF8"),
        (b'{"n":Infinity}', "INVALID_NUMBER"),
        (b'{"n":-Infinity}', "INVALID_NUMBER"),
        (b'{"n":-}', "INVALID_JSON"),
        (b"{}{}", "INVALID_JSON"),
        (b"{1: 0}", "INVALID_JSON"),
        (b'{"x": true,}', "INVALID_JSON"),
        (b'{"x": [1,]}', "INVALID_JSON"),
        (b'{"x": 1.0, "x": 2}', "INVALID_NUMBER"),
        (b'{"x": 1, "x": 2.0}', "DUPLICATE_KEY"),
        (wire({str(i): i for i in range(33)}), "COLLECTION_LIMIT"),
        (wire({**DRAFT, "role": "😀" * 1025}), "FIELD_LIMIT"),
        (wire({**DRAFT, "role": "a\rb\u202ec"}), "INVALID_SPEC_SHAPE"),
        (wire({**DRAFT, "role": "a\x00b"}), "INVALID_SPEC_SHAPE"),
        (wire({**DRAFT, "preconditions": ["x" * 4096] * 13}), "FIELD_LIMIT"),
    ],
)
def test_boundary_discriminates(raw, code):
    with pytest.raises(PromptOptimizerError) as caught:
        parse_spec_json(raw)
    assert caught.value.error.code == code


@pytest.mark.parametrize("limit", [True, False, 0, -1, 65537, "7", 1.0, None])
def test_override_strict(limit):
    with pytest.raises(PromptOptimizerError) as caught:
        parse_spec_json(b"{}", max_input_bytes=limit)
    assert caught.value.error.code == "INVALID_ARGUMENT"


def test_argument_shape_and_precedence():
    class ByteSubclass(bytes):
        pass

    for raw in (ByteSubclass(), bytearray(), True, "{}"):
        with pytest.raises(PromptOptimizerError) as caught:
            parse_spec_json(raw)
        assert caught.value.error.code == "INVALID_ARGUMENT"
    with pytest.raises(PromptOptimizerError) as caught:
        parse_spec_json(b"\xffx", max_input_bytes=1)
    assert caught.value.error.code == "INPUT_TOO_LARGE"
    for operation in (validate, analyze_structure, compose):
        with pytest.raises(PromptOptimizerError) as caught:
            operation(object())
        assert caught.value.error.code == "INVALID_ARGUMENT"
    for operation in (validate, analyze_structure):
        with pytest.raises(PromptOptimizerError) as caught:
            operation(parse_spec_json(wire(DRAFT)), level=False)
        assert caught.value.error.code == "INVALID_ARGUMENT"


@pytest.mark.parametrize(
    "override",
    [
        {"role": ""},
        {"output_format": "md"},
        {"scope": {"future": []}},
        {"key_points": True},
        {"constraints": [{"id": "lower", "kind": "hard", "clause": "x"}]},
        {"constraints": [{"id": "C1", "kind": "other", "clause": "x"}]},
        {"quality_gates": [{"id": "G1", "criterion": "c", "extra": False}]},
        {"profile": None},
        {"schema_version": True},
    ],
)
def test_strict_shape(override):
    with pytest.raises(PromptOptimizerError) as caught:
        parse_spec_json(wire({**DRAFT, **override}))
    assert caught.value.error.code == "INVALID_SPEC_SHAPE"


def test_redaction_internal_exception_context_and_log(monkeypatch, caplog):
    from pac_sdk import _domain

    sentinel = "PAC_TEST_CUSTOM_SENTINEL"

    def failure(*args, **kwargs):
        raise ValueError(sentinel, {"raw": sentinel})

    monkeypatch.setattr(_domain, "spec_from_value", failure)
    with pytest.raises(PromptOptimizerError) as caught:
        parse_spec_json(wire(DRAFT))
    error = caught.value
    logging.getLogger("reference").error("%s", error)
    assert error.error.code == "INTERNAL_ERROR"
    assert error.error.path == ()
    assert error.__cause__ is error.__context__ is None
    assert error.__suppress_context__
    for exposed in (
        error.args,
        error,
        repr(error),
        error.error.canonical_json,
        caplog.text,
    ):
        assert sentinel not in str(exposed)


def test_values_are_transitively_immutable_and_copyable():
    nominal = copy.deepcopy(SF_VALID)
    spec = parse_spec_json(wire(nominal))
    snapshot = spec.canonical_json
    artifact = compose(spec)
    result = validate_artifact(artifact, expected_spec=spec)
    analysis = analyze_structure(spec)
    nominal["scope"]["include"][0] = "changed"
    clone = json.loads(snapshot)
    clone["constraints"][0]["clause"] = "changed"
    assert spec.canonical_json == snapshot
    for value, name in (
        (spec, "role"),
        (spec.scope, "include"),
        (spec.constraints[0], "clause"),
        (artifact, "body"),
        (artifact.hard_clauses[0], "id"),
        (artifact.provenance.bundle, "engine"),
        (analysis.sections[0], "name"),
        (result, "valid"),
    ):
        with pytest.raises(FrozenInstanceError):
            setattr(value, name, "changed")
        assert copy.copy(value) is value and copy.deepcopy(value) is value
    with pytest.raises(TypeError):
        replace(spec, role="changed")
    for value_type in (PromptSpec, PromptArtifact):
        with pytest.raises(TypeError):
            value_type()
    with pytest.raises(TypeError):
        spec.__reduce__()
    with pytest.raises(TypeError):
        spec.__setstate__([])
    assert spec.canonical_json == snapshot


def test_draft_delivery_and_diagnostic_order():
    spec = parse_spec_json(
        wire(
            {
                **DRAFT,
                "intent": " ",
                "scope": {"include": ["A", " a "], "exclude": ["a", " A "]},
                "inputs": [
                    {"id": "A", "description": "d"},
                    {"id": "A", "description": " "},
                ],
            }
        )
    )
    draft = validate(spec, level="draft")
    assert [(i.code, i.path) for i in draft.issues] == [
        ("EMPTY_TEXT", ("intent",)),
        ("DUPLICATE_SCOPE_ENTRY", ("scope", "include", 1)),
        ("SCOPE_CONFLICT", ("scope", "exclude", 0)),
        ("DUPLICATE_SCOPE_ENTRY", ("scope", "exclude", 1)),
        ("SCOPE_CONFLICT", ("scope", "exclude", 1)),
        ("EMPTY_TEXT", ("inputs", 1, "description")),
        ("DUPLICATE_ID", ("inputs", 1, "id")),
    ]
    assert [i.code for i in validate(spec).issues[:5]] == ["REQUIRED_FIELD"] * 5
    many = parse_spec_json(wire({**DRAFT, "key_points": [" "] * 33}))
    assert [i.code for i in validate(many, level="draft").issues] == [
        *["EMPTY_TEXT"] * 31,
        "ISSUE_LIMIT",
    ]


@given(
    st.text(
        alphabet=st.characters(blacklist_categories=("Cc", "Cs")),
        min_size=1,
        max_size=100,
    )
)
@settings(database=None, derandomize=True, max_examples=50)
def test_arbitrary_unicode_canonicalizes_both_json_escape_styles(literal):
    spec = {**DRAFT, "context": literal}
    escaped = json.dumps(spec).encode()
    canonical = parse_spec_json(wire(spec))
    assert parse_spec_json(escaped).canonical_json == canonical.canonical_json
    assert canonical.context == literal


def test_invalid_arity_and_kwargs_use_redacted_public_error():
    with pytest.raises(PromptOptimizerError) as caught:
        parse_spec_json()
    assert caught.value.error.code == "INVALID_ARGUMENT"
    with pytest.raises(PromptOptimizerError) as caught:
        parse_spec_json(b"{}", **{"PAC_TEST_UNRECOGNIZED_ARGUMENT": True})
    error = caught.value
    assert error.error.code == "INVALID_ARGUMENT"
    assert error.__context__ is error.__cause__ is None
    assert "PAC_TEST_UNRECOGNIZED_ARGUMENT" not in repr(error)
