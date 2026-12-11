#!/usr/bin/env bash
# Build the package subtree with the pinned local toolchain. The caller isolates the network.
set -euo pipefail

if [ "$#" -ne 4 ]; then
  printf '%s\n' 'Usage: build_offline.sh PACKAGE_DIRECTORY BUILD_PYTHON UV SCRATCH_DIRECTORY' >&2
  exit 2
fi
package=$(realpath "$1")
build_python=$2
uv=$3
scratch=$4
mkdir "$scratch"
scratch=$(realpath "$scratch")
export UV_CACHE_DIR="$scratch/uv-cache"
export SOURCE_DATE_EPOCH=1764751604

mkdir "$scratch/package" "$scratch/dist"
for name in pyproject.toml MANIFEST.in README.md src contracts tests examples; do
  cp -R "$package/$name" "$scratch/package/$name"
done
mkdir "$scratch/package/docs"
cp "$package/docs/"{G2_Owner_Decision_Record.md,Contract_Provenance_Manifest.json} "$scratch/package/docs"
"$uv" --no-config build --offline --no-index --no-build-isolation --python "$build_python" \
  --sdist --out-dir "$scratch/dist" "$scratch/package"
sdist=("$scratch"/dist/*.tar.gz)
test "${#sdist[@]}" -eq 1
"$uv" --no-config build --offline --no-index --no-build-isolation --python "$build_python" \
  --wheel --out-dir "$scratch/dist" "${sdist[0]}"
