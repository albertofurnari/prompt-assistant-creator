"""Validate case payloads with the frozen local JSON Schema registry."""

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator
from referencing import Registry, Resource


def references(node):
    if isinstance(node, dict):
        if "$ref" in node:
            yield node["$ref"]
        for value in node.values():
            yield from references(value)
    elif isinstance(node, list):
        for value in node:
            yield from references(value)


def main():
    directory = Path(sys.argv[1])
    documents = {
        p.name: json.loads(p.read_bytes()) for p in directory.glob("*.schema.json")
    }
    assert len(documents) == 6
    registry = Registry().with_resources(
        (doc["$id"], Resource.from_contents(doc)) for doc in documents.values()
    )
    validators = {}
    for name, doc in documents.items():
        Draft202012Validator.check_schema(doc)
        resolver = registry.resolver(doc["$id"])
        for ref in references(doc):
            resolver.lookup(ref)
        validators[name] = Draft202012Validator(doc, registry=registry)
    cases = json.load(sys.stdin)
    mismatches = []
    for case, schema, payload, expected in cases:
        observed = validators[schema].is_valid(payload)
        if observed != expected:
            mismatches.append((case, schema, observed, expected))
    assert not mismatches, mismatches
    print(len(cases))


if __name__ == "__main__":
    main()
