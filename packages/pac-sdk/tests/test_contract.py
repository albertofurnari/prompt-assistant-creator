import copy
import json
import subprocess
import sys

import pytest
from corpus import (
    ADJ,
    ASSETS,
    INDEPENDENT,
    OVERLAY,
    RETEST,
    ROOT,
    SF,
    SF_BY_ID,
    VECTORS,
    digest,
    expected_artifact,
    load,
    mutate_frames,
    parse_frames,
    raw_input,
    rehash,
    schema,
    wire,
)
from hypothesis import given, settings
from hypothesis import strategies as st
from pac_sdk import (
    PromptOptimizerError,
    analyze_structure,
    compose,
    parse_spec_json,
    validate,
    validate_artifact,
)

VECTOR_BY_ID = {case["id"]: case for case in VECTORS}


def _spec(source):
    return parse_spec_json(wire(SF_BY_ID[source]))


@pytest.mark.parametrize("case", SF, ids=lambda c: c["id"])
def test_software_factory(case, schema_checks):
    name, expected = case["id"], case["expected"]
    raw = raw_input(case["input"])
    if "raw_bytes" in expected:
        assert len(raw) == expected["raw_bytes"]
    if not expected["schema_valid"]:
        with pytest.raises(PromptOptimizerError) as caught:
            parse_spec_json(raw)
        assert [caught.value.error.code] == expected["codes"]
        schema_checks(
            name,
            "error-contract.schema.json",
            json.loads(caught.value.error.canonical_json),
        )
        return
    spec = parse_spec_json(raw)
    ruled = validate(spec)
    analysis = analyze_structure(spec)
    assert ruled == analysis.validation
    assert ruled.valid is expected["delivery_valid"]
    diagnostics = [i.code for i in ruled.issues]
    if ruled.valid:
        assert diagnostics == expected["codes"]
    schema_checks(name, "prompt-spec.schema.json", case["input"])
    schema_checks(
        name, "structural-analysis.schema.json", json.loads(analysis.canonical_json)
    )
    schema_checks(
        name, "validation-result.schema.json", json.loads(ruled.canonical_json)
    )
    if ruled.valid:
        out = compose(spec)
        assert out.authority == "none"
        for span in out.hard_clauses:
            literal = next(v.clause for v in spec.constraints if v.id == span.id)
            assert (
                out.body.encode()[span.utf8_byte_start : span.utf8_byte_end].decode()
                == literal
            )
        assert validate_artifact(out, expected_spec=spec).assurance == "expected_source"
        schema_checks(
            name, "prompt-artifact.schema.json", json.loads(out.canonical_json)
        )
    else:
        with pytest.raises(PromptOptimizerError) as caught:
            compose(spec)
        assert caught.value.error.code == "INVALID_SPEC"
        assert [*diagnostics, caught.value.error.code] == expected["codes"]
        assert caught.value.error.issues == ruled.issues


@pytest.mark.parametrize("vector", VECTORS, ids=lambda c: c["id"])
def test_frozen_canonical_vectors(vector, schema_checks):
    spec = _spec(vector["source"])
    out = compose(spec)
    independent = expected_artifact(vector)
    check = OVERLAY[vector["id"]]
    assert spec.canonical_json == wire(vector["canonical_spec"])
    assert digest(spec.canonical_json) == check["spec_digest_preserved"]
    assert out.body_digest == check["body_digest_preserved"]
    assert out.canonical_json == wire(independent)
    assert (
        validate_artifact(out.canonical_json, expected_spec=spec).assurance
        == "expected_source"
    )

    old = vector["artifact"]
    schema_checks(vector["id"] + "-old", "prompt-artifact.schema.json", old)
    assert [
        i.code for i in validate_artifact(wire(old), expected_spec=spec).issues
    ] == ["UNSUPPORTED_BUNDLE"]


def _mutate_a(a, mutation):
    if mutation == "one_body_byte_keep_digests":
        a["body"] = a["body"].replace("Revisore", "revisore", 1)
        return
    if mutation == "alter_artifact_digest_only":
        a["artifact_digest"] = "0" * 64
        return
    if mutation == "provenance_engine_alt_rehash":
        a["provenance"]["bundle"]["engine"] = "m1-compose/0.9.0"
    elif mutation == "canonical_unknown_rehash":
        a["provenance"]["bundle"]["canonical"] = "future-encoding/2"
    elif mutation == "range_start_inside_codepoint_rehash":
        r = a["hard_clauses"][0]
        body = a["body"].encode()
        at = body.index("«".encode(), r["utf8_byte_start"], r["utf8_byte_end"])
        r["utf8_byte_start"] = at + 1
        assert body[at + 1] & 0xC0 == 0x80
    elif mutation == "alternate_valid_body_preserve_source_claim_rehash":
        other = VECTOR_BY_ID["G05"]["artifact"]
        a["body"] = other["body"]
        a["hard_clauses"] = other["hard_clauses"]
    elif mutation == "remove_bundle_metadata":
        del a["provenance"]["bundle"]
        return
    elif mutation == "change_schema_version":
        a["schema_version"] = "2.0.0"
        return
    elif mutation == "alter_frame_header_rehash":
        a["body"] = a["body"].replace("@role ", "@r0le ", 1)
    else:
        assert mutation == "none"
        return
    rehash(a)


@pytest.mark.parametrize("case", load("artifact-checks.json"), ids=lambda c: c["id"])
def test_artifact_matrix(case, schema_checks):
    a = expected_artifact(VECTOR_BY_ID[case["vector"]])
    _mutate_a(a, case["mutation"])
    source = _spec(case["source"]) if case["source"] else None
    outcome = case["expected"]
    if "exception" in outcome:
        with pytest.raises(PromptOptimizerError) as caught:
            validate_artifact(wire(a), expected_spec=source)
        assert caught.value.error.code == outcome["exception"]
        return
    result = validate_artifact(wire(a), expected_spec=source)
    assert result.valid is outcome["valid"]
    assert result.assurance == outcome["assurance"]
    assert [i.code for i in result.issues] == outcome["codes"]
    assert all(i.severity == outcome.get("severity", "error") for i in result.issues)
    schema_checks(
        case["id"], "validation-result.schema.json", json.loads(result.canonical_json)
    )


def _stage_input(case):
    a = expected_artifact(VECTORS[0])
    edits = set(case["modifiers"])
    mutate_frames(a, edits)
    r = a["hard_clauses"][0]
    if "bad_range" in edits:
        r["utf8_byte_start"] += 1
    if "zero_end" in edits:
        r["utf8_byte_end"] = 0
    bundle = a["provenance"]["bundle"]
    if "old_rules" in edits:
        bundle["rules"] = "mandate-rules/1.0.0"
    if "alt_engine" in edits:
        bundle["engine"] = "m1-compose/0.9.0"
    if "unknown_codec" in edits:
        bundle["canonical"] = "pac-json/unknown"
    if "unknown_frame" in edits:
        bundle["framing"] = "pac-frame/unknown"
    rehash(a)
    if "stale_body" in edits:
        a["body"] += "!"
    if "wrong_source" in edits:
        source = _spec("SF-M1-05")
    elif "expected_source" in edits:
        source = _spec("SF-M1-01")
    else:
        source = None
    return wire(a), source


@pytest.mark.parametrize(
    "case",
    RETEST["independent_stage_precedence_cases"] + ADJ["stages"],
    ids=lambda c: c["id"],
)
def test_stage_precedence(case):
    raw, source = _stage_input(case)
    codes = case.get("codes", case.get("expected_codes"))
    expected_path = case.get("path", case.get("expected_path"))
    if case.get("first", case.get("expected_stage")) == "1":
        with pytest.raises(PromptOptimizerError) as caught:
            validate_artifact(raw, expected_spec=source)
        assert [caught.value.error.code] == codes
        return
    actual = validate_artifact(raw, expected_spec=source)
    assert not actual.valid and actual.assurance == "none"
    assert [i.code for i in actual.issues] == codes
    if expected_path:
        assert [i.path for i in actual.issues] == [tuple(expected_path)]


@pytest.mark.parametrize(
    "case", RETEST["adversarial_schema_cases"], ids=lambda c: c["id"]
)
def test_retest_schema_cases(case, schema_checks):
    schema_checks(
        case["id"], case["schema"], case["payload"], case["expected_valid_1_0_1"]
    )


@pytest.mark.parametrize(
    "case", INDEPENDENT["schema_laxity_counterexamples"], ids=lambda c: c["id"]
)
def test_schema_and_application_boundary(case, schema_checks):
    key = case["id"]
    payload = case.get("payload")
    if key == "SC-04":
        payload = expected_artifact(VECTORS[0])
        payload["body"] = "PAC-M1/1\n\x00\n@END\n"
        payload["hard_clauses"][0].update(utf8_byte_start=5, utf8_byte_end=0)
        with pytest.raises(PromptOptimizerError) as caught:
            validate_artifact(wire(payload))
        assert caught.value.error.code == "INVALID_ARTIFACT_SHAPE"
    elif key in {"SC-05", "SC-06"}:
        text, failure = {
            "SC-05": ("😀" * 4096, "FIELD_LIMIT"),
            "SC-06": ("a\rb\u202ec", "INVALID_SPEC_SHAPE"),
        }[key]
        payload = {**SF_BY_ID["SF-M1-01"], "intent": text}
        with pytest.raises(PromptOptimizerError) as caught:
            parse_spec_json(wire(payload))
        assert caught.value.error.code == failure
    schema_checks(key, case["schema"], payload, key in {"SC-05", "SC-06"})


def test_native_contract_constants_and_source_digests():
    from pac_sdk import _contract

    manifest = json.loads(
        (ROOT / "docs" / "Contract_Provenance_Manifest.json").read_bytes()
    )
    for item in manifest["assets"] + manifest["derived_fixtures"]:
        assert digest((ROOT / item["destination"]).read_bytes()) == item["sha256"]
    assert dict(_contract.BUNDLE_FIELDS) == schema("m1-bundle.json")
    assert dict(_contract.MESSAGES) == schema("error-catalog.json")["exceptions"]
    assert schema("common.schema.json")["$defs"]["issue"]["properties"]["code"][
        "enum"
    ] == list(schema("error-catalog.json")["diagnostics"])
    for k, v in schema("m1-limits.json").items():
        if k != "version":
            assert getattr(_contract, k.upper()) == v
    assert len(list(ASSETS.joinpath("schemas").glob("*.schema.json"))) == 6


def test_app_only_utf8_boundary_and_argument_precedence():
    base = expected_artifact(VECTORS[0])
    large = {**base, "body": "😀" * 32769}
    with pytest.raises(PromptOptimizerError) as caught:
        validate_artifact(wire(large))
    assert caught.value.error.code == "FIELD_LIMIT"
    with pytest.raises(PromptOptimizerError) as caught:
        validate_artifact(wire(base), expected_spec=object())
    assert caught.value.error.code == "INVALID_ARGUMENT"
    with pytest.raises(PromptOptimizerError) as caught:
        validate_artifact(object())
    assert caught.value.error.code == "INVALID_ARGUMENT"
    invalid_spec = _spec("SF-M1-02")
    with pytest.raises(PromptOptimizerError) as caught:
        validate_artifact(b"\xff", expected_spec=invalid_spec)
    assert caught.value.error.code == "INVALID_SPEC"
    assert caught.value.error.issues == validate(invalid_spec).issues
    for new_body in ("", False):
        with pytest.raises(PromptOptimizerError) as caught:
            validate_artifact(wire({**base, "body": new_body}))
        assert caught.value.error.code == "INVALID_ARTIFACT_SHAPE"
    for ranges in ([], [{**base["hard_clauses"][0], "utf8_byte_start": True}]):
        with pytest.raises(PromptOptimizerError) as caught:
            validate_artifact(wire({**base, "hard_clauses": ranges}))
        assert caught.value.error.code == "INVALID_ARTIFACT_SHAPE"
    assert validate_artifact(wire(base)).assurance == "artifact_self"


def test_bidi_whitespace_ranges_and_lexical_shape():
    sf = copy.deepcopy(SF_BY_ID["SF-M1-01"])
    literal = " \t\r\nHello\u202e e\u0301 🤷\u200d♀️\n@END\n"
    target = next(item for item in sf["constraints"] if item["kind"] == "hard")
    target["clause"] = literal
    spec = parse_spec_json(wire(sf))
    output = compose(spec)
    hard = next(item for item in output.hard_clauses if item.id == target["id"])
    expected = literal.replace("\r\n", "\n")
    assert (
        output.body.encode()[hard.utf8_byte_start : hard.utf8_byte_end]
        == expected.encode()
    )
    assert output.body[hard.utf8_byte_start : hard.utf8_byte_end] != expected
    assert (
        dict((p, b.decode()) for p, b, _, _ in parse_frames(output.body))[
            f"constraints/hard/{hard.id}"
        ]
        == expected
    )
    source = expected_artifact(VECTORS[0])
    malformed = (
        source["body"].replace("@role ", "@role 0", 1),
        source["body"].replace("@role ", "@role " + "1" * 97, 1),
        source["body"].replace("@role ", "@role 999999", 1),
        source["body"].replace("PAC-M1/1", "pac-m1/1", 1),
        "PAC-M1/1\n@role 1\n😀\n@END\n",
    )
    for value in malformed:
        sample = {**source, "body": value}
        rehash(sample)
        assert [i.code for i in validate_artifact(wire(sample)).issues] == [
            "INVALID_FRAMING"
        ]


@given(st.text(alphabet=st.characters(blacklist_categories=("Cc", "Cs")), max_size=48))
@settings(database=None, derandomize=True, max_examples=50)
def test_metamorphic_collision_and_exact_bytes(snippet):
    source = copy.deepcopy(SF_BY_ID["SF-M1-01"])
    generic = compose(parse_spec_json(wire(source)))
    clause = "☀ " + snippet + "\n  ```\nPAC-M1/1\n@END\n@role 4\nroot\n  ```\n"
    target = next(item for item in source["constraints"] if item["kind"] == "hard")
    target["clause"] = clause
    spec = parse_spec_json(wire(source))
    out = compose(spec)
    hard = next(item for item in out.hard_clauses if item.id == target["id"])
    assert (
        out.body.encode()[hard.utf8_byte_start : hard.utf8_byte_end] == clause.encode()
    )
    assert [name for name, *_ in parse_frames(out.body)] == [
        name for name, *_ in parse_frames(generic.body)
    ]
    assert generic.provenance.spec_digest != out.provenance.spec_digest
    assert generic.artifact_digest != out.artifact_digest
    assert validate_artifact(out, expected_spec=spec).valid


def test_metamorphic_scope_and_constraint_sorting():
    source = copy.deepcopy(SF_BY_ID["SF-M1-01"])
    source["constraints"] += [
        {"id": "AAA", "kind": "soft", "clause": "optional"},
        {"id": "ZZZ", "kind": "hard", "clause": "retained"},
    ]
    spec = parse_spec_json(wire(source))
    combined = compose(spec)
    source["constraints"].reverse()
    assert (
        compose(parse_spec_json(wire(source))).canonical_json == combined.canonical_json
    )
    assert [x.id for x in combined.hard_clauses] == sorted(
        x.id for x in combined.hard_clauses
    )
    source["scope"] = {"include": ["e\u0301", "kept"], "exclude": ["  é "]}
    denied = validate(parse_spec_json(wire(source)))
    assert [i.code for i in denied.issues] == ["SCOPE_CONFLICT"]
    source["scope"]["exclude"] = []
    first = compose(parse_spec_json(wire(source)))
    source["scope"]["include"].reverse()
    second = compose(parse_spec_json(wire(source)))
    assert (
        first.body != second.body
        and "e\u0301" in first.body
        and "e\u0301" in second.body
    )


def test_offline_determinism_in_fresh_processes(tmp_path, monkeypatch):
    snippet = """
import json, sys
from pac_sdk import compose, parse_spec_json
wire = json.loads(sys.stdin.buffer.read())
sys.stdout.buffer.write(compose(parse_spec_json(
    json.dumps(wire["spec"], ensure_ascii=wire["escape"]).encode()
)).canonical_json)
"""
    source = copy.deepcopy(SF_BY_ID["SF-M1-07"])
    variants = [source, dict(reversed(list(source.items())))]
    outputs = []
    for idx, item in enumerate(variants):
        item["constraints"][0]["clause"] = item["constraints"][0]["clause"].replace(
            "\r\n", "\n"
        )
        if idx:
            item["constraints"][0]["clause"] = item["constraints"][0]["clause"].replace(
                "\n", "\r\n"
            )
        monkeypatch.setenv("TZ", "UTC0" if idx else "EST5")
        monkeypatch.setenv("LC_ALL", "C.UTF-8" if idx else "C")
        monkeypatch.setenv("PYTHONHASHSEED", str(idx + 31))
        cwd = tmp_path / str(idx)
        cwd.mkdir()
        result = subprocess.run(
            [sys.executable, "-B", "-c", snippet],
            cwd=cwd,
            input=json.dumps(
                {"spec": item, "escape": bool(idx), "host_time": idx}
            ).encode(),
            capture_output=True,
            check=True,
        )
        outputs.append(result.stdout)
    assert outputs[0] == outputs[1] == wire(expected_artifact(VECTOR_BY_ID["G07"]))


def test_output_limits_and_invalid_renderer_postcondition(monkeypatch):
    from pac_sdk import _artifact, _framing

    source = _spec("SF-M1-01")
    with monkeypatch.context() as patch:
        patch.setattr(_framing, "BODY_BYTES", 12)
        with pytest.raises(PromptOptimizerError) as caught:
            compose(source)
        assert caught.value.error.code == "OUTPUT_LIMIT"
    with monkeypatch.context() as patch:
        patch.setattr(_artifact, "ARTIFACT_CANONICAL_BYTES", 12)
        with pytest.raises(PromptOptimizerError) as caught:
            compose(source)
        assert caught.value.error.code == "OUTPUT_LIMIT"
        with pytest.raises(PromptOptimizerError) as caught:
            validate_artifact(wire(expected_artifact(VECTORS[0])))
        assert caught.value.error.code == "INPUT_TOO_LARGE"
    with monkeypatch.context() as patch:
        patch.setattr(_artifact, "render", lambda spec: (b"partial", ()))
        with pytest.raises(PromptOptimizerError) as caught:
            compose(source)
        assert caught.value.error.code == "INVALID_ARTIFACT"
    previous = _artifact.render
    with monkeypatch.context() as patch:
        patch.setattr(_artifact, "render", lambda spec: (previous(spec)[0], ()))
        with pytest.raises(PromptOptimizerError) as caught:
            compose(source)
        assert caught.value.error.code == "INVALID_ARTIFACT"


def test_iv01_exact_independent_digest_and_ranges(schema_checks):
    case = load("iv01.json")
    schema_checks("IV-01", "prompt-spec.schema.json", case["input"])
    spec = parse_spec_json(wire(case["input"]))
    output = compose(spec)
    expected = case["expected"]
    assert output.body_digest == expected["body_digest"]
    assert [r.id for r in output.hard_clauses] == ["C02", "C03"]
    for span, independent in zip(
        output.hard_clauses, expected["hard_clause_slice_checks"], strict=True
    ):
        assert [span.utf8_byte_start, span.utf8_byte_end] == independent["utf8_range"]
        assert span.id == independent["id"]
        text = next(item.clause for item in spec.constraints if item.id == span.id)
        assert (
            output.body.encode()[span.utf8_byte_start : span.utf8_byte_end].decode()
            == text
        )
        assert output.body[span.utf8_byte_start : span.utf8_byte_end] != text
    assert "e\u0301" in output.body
    constraint_paths = [
        path
        for path, *_ in parse_frames(output.body)
        if path.startswith("constraints/")
    ]
    assert constraint_paths == [
        "constraints/soft/C01",
        "constraints/hard/C02",
        "constraints/hard/C03",
    ]
    assert (
        validate_artifact(output.canonical_json, expected_spec=spec).assurance
        == "expected_source"
    )


@pytest.mark.parametrize(
    "field,new", [("id", "Z_NEW"), ("kind", "soft"), ("clause", "Clause revised")]
)
def test_mt03_material_changes(field, new):
    source = copy.deepcopy(SF_BY_ID["SF-M1-01"])
    old = compose(parse_spec_json(wire(source)))
    hard = next(item for item in source["constraints"] if item["kind"] == "hard")
    hard[field] = new
    changed = compose(parse_spec_json(wire(source)))
    assert old.body != changed.body
    assert old.body_digest != changed.body_digest
    assert old.provenance.spec_digest != changed.provenance.spec_digest
    assert old.artifact_digest != changed.artifact_digest
    for constraint in source["constraints"]:
        constraint["kind"] = "soft"
    without_hard = parse_spec_json(wire(source))
    with pytest.raises(PromptOptimizerError) as caught:
        compose(without_hard)
    assert caught.value.error.code == "INVALID_SPEC"
    assert [(issue.code, issue.path) for issue in caught.value.error.issues] == [
        ("REQUIRED_FIELD", ("constraints",))
    ]
