#!/usr/bin/env bash
set -euo pipefail

case "$(uname -m)" in
  x86_64) arch=amd64 ;;
  aarch64) arch=arm64 ;;
  *) echo "::error::Unsupported Groma runner architecture"; exit 1 ;;
esac
repository=Lamassau/groma

# An app that lists release.services in groma.yaml releases each service on its own.
services=""
if [[ -f "$GROMA_CONFIG" ]]; then
  services=$(yq -o=json '.release.services // []' "$GROMA_CONFIG" | jq -r 'sort | join(",")')
fi
[[ "$services" =~ ^([a-z0-9][a-z0-9-]*(,[a-z0-9][a-z0-9-]*)*)?$ ]] || { echo "::error::Invalid release.services in groma.yaml"; exit 1; }

# groma-version, next to this script, is the version every app gets by default.
ref="${GROMA_REF:-$(tr -d '[:space:]' < "$(dirname "${BASH_SOURCE[0]}")/groma-version")}"
tag=""
if [[ "$ref" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  tag="$ref"
elif [[ "$ref" =~ ^[a-f0-9]{40}$ ]]; then
  # A commit: use the stable release made from it. Later jobs pass the commit an
  # earlier job resolved, so every job of a run installs the same build.
  tags=$(gh api --paginate "repos/$repository/releases?per_page=100" |
    jq -rs '.[ ][] | select(.draft == false and .prerelease == false) | .tag_name | select(test("^v[0-9]+\\.[0-9]+\\.[0-9]+$"))')
  while IFS= read -r candidate; do
    [[ -n "$candidate" ]] || continue
    if [[ "$(gh api "repos/$repository/commits/$candidate" --jq '.sha')" == "$ref" ]]; then tag="$candidate"; break; fi
  done <<< "$tags"
  # Groma also publishes a dev-SHA build of every commit on its develop branch.
  if [[ -z "$tag" && "$ALLOW_DEVELOPMENT_BUILD" == true ]]; then tag="dev-$ref"; fi
else
  echo "::error::groma-ref must be a stable version (vX.Y.Z) or a full commit SHA"
  exit 1
fi
if [[ -z "$tag" ]]; then
  echo "::error::Groma $ref is not a stable release; only dev may use a development build"
  exit 1
fi
prerelease=false
if [[ "$tag" == dev-* ]]; then prerelease=true; fi
gh api "repos/$repository/releases/tags/$tag" |
  jq -e --arg tag "$tag" --argjson prerelease "$prerelease" '.draft == false and .prerelease == $prerelease and .tag_name == $tag' >/dev/null
resolved=$(gh api "repos/$repository/commits/$tag" --jq '.sha')
[[ "$resolved" =~ ^[a-f0-9]{40}$ ]]
[[ "$tag" == v* || "$resolved" == "$ref" ]]
ref="$resolved"

tmp=$(mktemp -d "$RUNNER_TEMP/groma-release.XXXXXX")
trap 'unlink "$tmp/SHA256SUMS" 2>/dev/null || true; unlink "$tmp/${archive:-}" 2>/dev/null || true; rmdir "$tmp" 2>/dev/null || true' EXIT
gh release download "$tag" --repo "$repository" --pattern SHA256SUMS --dir "$tmp"
archive="groma-deploy-linux-$arch.tar.gz"
gh release download "$tag" --repo "$repository" --pattern "$archive" --dir "$tmp"
checksum=$(awk -v name="$archive" 'NF==2 && ($2==name || $2=="*"name) {print $1}' "$tmp/SHA256SUMS")
[[ "$checksum" =~ ^[a-f0-9]{64}$ ]]
if [[ -n "$EXPECTED_CHECKSUM" && "$checksum" != "$EXPECTED_CHECKSUM" ]]; then
  echo "::error::Groma archive changed since validation"
  exit 1
fi
printf '%s  %s\n' "$checksum" "$tmp/$archive" | sha256sum -c -
mkdir -p "$GITHUB_WORKSPACE/toolkit/bin"
binary="$GITHUB_WORKSPACE/toolkit/bin/groma-deploy"
# Extract only the regular executable, never archive paths or links.
python3 - "$tmp/$archive" "$binary" <<'PY'
import os
import shutil
import sys
import tarfile
with tarfile.open(sys.argv[1], "r:gz") as archive:
    matches = [entry for entry in archive if entry.name in ("groma-deploy", "./groma-deploy")]
    if len(matches) != 1 or not matches[0].isfile() or not 0 < matches[0].size <= 256 * 1024 * 1024:
        raise SystemExit("Invalid Groma release binary")
    with archive.extractfile(matches[0]) as source, open(sys.argv[2], "xb") as target:
        shutil.copyfileobj(source, target)
    os.chmod(sys.argv[2], 0o700)
PY
[[ "$("$binary" version)" == "${tag#v}" ]]
[[ "$("$binary" --revision)" == "$ref" ]]
printf 'revision=%s\nchecksum=%s\nservices=%s\n' "$ref" "$checksum" "$services" >> "$GITHUB_OUTPUT"
printf 'Installed groma-deploy %s\n' "$ref"
