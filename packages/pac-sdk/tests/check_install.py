"""Audit the installed package in an initially empty runtime-only venv."""

import ast
import importlib.metadata
import importlib.util
import json
import site
import sys
import sysconfig
from pathlib import Path

ALLOWED = frozenset(
    {
        "__future__",
        "collections",
        "dataclasses",
        "functools",
        "hashlib",
        "inspect",
        "json",
        "re",
        "types",
        "typing",
        "unicodedata",
    }
)


def runtime_audit():
    assert sys.flags.isolated and sys.dont_write_bytecode
    assert sys.prefix != sys.base_prefix and not site.ENABLE_USER_SITE
    assert (
        "include-system-site-packages = false"
        in (Path(sys.prefix) / "pyvenv.cfg").read_text()
    )
    assert importlib.util.find_spec("prompt_optimizer") is None
    dists = {d.metadata["Name"] for d in importlib.metadata.distributions()}
    assert dists == {"pac-sdk"}, dists

    from pac_sdk import (
        analyze_structure,
        compose,
        parse_spec_json,
        validate,
        validate_artifact,
    )

    module = importlib.util.find_spec("pac_sdk")
    package = Path(module.origin).parent
    purelib = Path(sysconfig.get_path("purelib")).resolve()
    assert package.parent.resolve() == purelib
    dist = importlib.metadata.distribution("pac-sdk")
    assert not dist.requires and not dist.entry_points
    expected = {p.name for p in package.iterdir()}
    recorded = {p.name for p in dist.files if p.parts[0] == "pac_sdk"}
    assert expected == recorded and "py.typed" in expected
    assert all(n.endswith(".py") or n == "py.typed" for n in expected)
    graph = {}
    for file in sorted(package.glob("*.py")):
        deps = set()
        for node in ast.walk(ast.parse(file.read_bytes())):
            if isinstance(node, ast.Import):
                assert all(alias.name.split(".")[0] in ALLOWED for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    assert node.level == 1 and node.module
                    deps.add(node.module)
                else:
                    assert node.module.split(".")[0] in ALLOWED
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in {
                    "open",
                    "exec",
                    "eval",
                    "compile",
                    "__import__",
                }
        graph[file.stem] = sorted(deps)

    visited = set()

    def visit(name, ancestors):
        assert name not in ancestors
        if name not in visited:
            for dep in graph[name]:
                visit(dep, ancestors | {name})
            visited.add(name)

    for name in graph:
        visit(name, set())
    raw = sys.stdin.buffer.read(65_537)
    spec = parse_spec_json(raw)
    artifact = compose(spec)
    assert validate(spec).valid and analyze_structure(spec).validation.valid
    assert (
        validate_artifact(artifact.canonical_json, expected_spec=spec).assurance
        == "expected_source"
    )
    assert artifact.authority == "none"
    print(
        json.dumps(
            {
                "digest": artifact.artifact_digest,
                "graph": graph,
                "namespace": package.name,
                "provider_dependencies": [],
                "python": list(sys.version_info[:3]),
                "runtime_distributions": sorted(dists),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    runtime_audit()
