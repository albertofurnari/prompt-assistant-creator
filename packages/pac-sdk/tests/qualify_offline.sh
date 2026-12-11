#!/usr/bin/env bash
# Test an installed wheel on both supported interpreters.
# Run under a network namespace with an empty environment.
set -euo pipefail

if [ "$#" -ne 5 ]; then
  printf '%s\n' 'Usage: qualify_offline.sh PACKAGE WHEEL VERIFIED_TOOL_WHEELHOUSE UV SCRATCH_DIRECTORY' >&2
  exit 2
fi
package=$(realpath "$1")
wheel=$(realpath "$2")
tools=$(realpath "$3")
uv=$4
mkdir "$5"
scratch=$(realpath "$5")
mkdir "$scratch"/{outside,home}
export HOME="$scratch/home" UV_CACHE_DIR="$scratch/uv-cache"
export HYPOTHESIS_STORAGE_DIRECTORY="$scratch/hypothesis"
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1

cd "$scratch/outside"
for version in 3.11 3.12; do
  base="/usr/bin/python$version"
  for profile in runtime test; do
    "$base" -I -B -m venv --without-pip "$scratch/$profile-$version"
    python="$scratch/$profile-$version/bin/python"
    "$python" -I -B -c '
import importlib.metadata, importlib.util
assert not list(importlib.metadata.distributions())
assert importlib.util.find_spec("pac_sdk") is None
assert importlib.util.find_spec("prompt_optimizer") is None
'
    wheels=("$wheel")
    if [ "$profile" = test ]; then
      wheels+=("$tools"/pure/*.whl)
      if [ "$version" = 3.12 ]; then wheels+=("$tools"/py312/*.whl); fi
    fi
    "$uv" --no-config pip install --offline --no-index --no-deps --link-mode copy \
      --python "$python" "${wheels[@]}"
    "$uv" --no-config pip check --offline --python "$python"
  done
  "$base" -I -B -c 'import json,sys; from pathlib import Path; print(json.dumps(json.loads(Path(sys.argv[1]).read_bytes())[0]["input"]))' \
    "$package/contracts/fixtures/software-factory.json" |
    "$scratch/runtime-$version/bin/python" -I -B "$package/tests/check_install.py" \
      > "$scratch/installed-$version.json"
done

export PAC_SCHEMA_ORACLE="$scratch/test-3.12/bin/python"
test_args=(-c "$package/pyproject.toml" "$package/tests" -q)
"$scratch/test-3.11/bin/python" -I -B -m pytest "${test_args[@]}" \
  --junitxml "$scratch/pytest-3.11.xml" | tee "$scratch/pytest-3.11.txt"
export COVERAGE_FILE="$scratch/coverage"
"$scratch/test-3.12/bin/python" -I -B -m coverage run --rcfile "$package/pyproject.toml" \
  -m pytest "${test_args[@]}" --junitxml "$scratch/pytest-3.12.xml" | tee "$scratch/pytest-3.12.txt"
"$scratch/test-3.12/bin/python" -I -B -m coverage json --rcfile "$package/pyproject.toml" \
  -o "$scratch/coverage.json"
"$scratch/test-3.12/bin/python" -I -B -m coverage report --rcfile "$package/pyproject.toml" \
  --fail-under 90 | tee "$scratch/coverage.txt"
"$scratch/test-3.12/bin/python" -I -B - "$package" "$scratch" <<'PY'
import json
from pathlib import Path
import sys
package, evidence = map(Path, sys.argv[1:])
report = json.loads((evidence / "coverage.json").read_bytes())
runtime = {file.name for file in (package / "src/pac_sdk").glob("*.py")}
assert {Path(file).name for file in report["files"]} == runtime
summary = report["totals"]
assert 100 * summary["covered_lines"] / summary["num_statements"] >= 90
observed = [json.loads((evidence / f"installed-{minor}.json").read_bytes()) for minor in ("3.11", "3.12")]
for report in observed:
    assert {name + ".py" for name in report["graph"]} == runtime
assert observed[0]["digest"] == observed[1]["digest"]
print("QG-META / QG-CORE-DEP-ZERO / coverage inventory: PASS")
PY
