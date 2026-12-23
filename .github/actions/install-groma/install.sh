#!/usr/bin/env bash
set -euo pipefail

[[ "$GROMA_REPOSITORY" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]]
case "$(uname -m)" in
  x86_64) arch=amd64 ;;
  aarch64) arch=arm64 ;;
  *) echo "::error::Unsupported Groma runner architecture"; exit 1 ;;
esac
ref="$GROMA_REF"
# Resolve only published stable releases. Revision inputs remain supported so
# validation and deployment jobs install exactly the same reviewed artifact.
# An app that lists release.services in groma.yaml releases each service on its own.
# Only the reviewed, checksummed service-selection build may do that.
services=""
if [[ -f "$GROMA_CONFIG" ]]; then
  services=$(yq -o=json '.release.services // []' "$GROMA_CONFIG" | jq -r 'sort | join(",")')
fi
[[ "$services" =~ ^([a-z0-9][a-z0-9-]*(,[a-z0-9][a-z0-9-]*)*)?$ ]] || { echo "::error::Invalid release.services in groma.yaml"; exit 1; }
selective=false
if [[ -n "$services" ]]; then
  [[ "$GROMA_REPOSITORY" == Lamassau/groma ]]
  selective=true
fi
if [[ "$selective" == true ]]; then
  ref=a0750d881ca37883857080d5511d1d4bbc5e2b53
  tag="dev-$ref"
elif [[ "$ref" == latest ]]; then
  if [[ "$ALLOW_LATEST" != true ]]; then
    echo "::error::This environment requires an exact stable Groma release"
    exit 1
  fi
  tag=$(gh api "repos/$GROMA_REPOSITORY/releases/latest" --jq '.tag_name')
elif [[ "$ref" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  tag="$ref"
elif [[ "$ref" =~ ^[a-f0-9]{40}$ ]]; then
  tag=""
  tags=$(gh api --paginate "repos/$GROMA_REPOSITORY/releases?per_page=100" |
    jq -rs '.[ ][] | select(.draft == false and .prerelease == false) | .tag_name | select(test("^v[0-9]+\\.[0-9]+\\.[0-9]+$"))')
  while IFS= read -r candidate; do
    [[ -n "$candidate" ]] || continue
    candidate_ref=$(gh api "repos/$GROMA_REPOSITORY/commits/$candidate" --jq '.sha')
    if [[ "$candidate_ref" == "$ref" ]]; then tag="$candidate"; break; fi
  done <<< "$tags"
else
  echo "::error::Groma ref must be a stable version or released commit (or latest in dev)"
  exit 1
fi
if [[ "$selective" == false && ! "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  echo "::error::No stable Groma release exists for $ref"
  exit 1
fi
gh api "repos/$GROMA_REPOSITORY/releases/tags/$tag" |
  jq -e --arg tag "$tag" --argjson selective "$selective" '.draft == false and .prerelease == $selective and .tag_name == $tag'  >/dev/null
ref=$(gh api "repos/$GROMA_REPOSITORY/commits/$tag" --jq '.sha')
[[ "$selective" == false || "$ref" == a0750d881ca37883857080d5511d1d4bbc5e2b53 ]]
[[ "$ref" =~ ^[a-f0-9]{40}$ ]]

tmp=$(mktemp -d "$RUNNER_TEMP/groma-release.XXXXXX")
trap 'unlink "$tmp/SHA256SUMS" 2>/dev/null || true; unlink "$tmp/${archive:-}" 2>/dev/null || true; rmdir "$tmp" 2>/dev/null || true' EXIT
gh release download "$tag" --repo "$GROMA_REPOSITORY" --pattern SHA256SUMS --dir "$tmp"
# Releases made before groma-deploy existed carry the same commands in groma.
program=groma-deploy
if ! grep -qE "^[a-f0-9]{64} [ *]groma-deploy-linux-$arch\.tar\.gz$" "$tmp/SHA256SUMS"; then program=groma; fi
archive="$program-linux-$arch.tar.gz"
gh release download "$tag" --repo "$GROMA_REPOSITORY" --pattern "$archive" --dir "$tmp"
checksum=$(awk -v name="$archive" 'NF==2 && ($2==name || $2=="*"name) {print $1}' "$tmp/SHA256SUMS")
[[ "$checksum" =~ ^[a-f0-9]{64}$ ]]
if [[ -n "$EXPECTED_CHECKSUM" && "$checksum" != "$EXPECTED_CHECKSUM" ]]; then
  echo "::error::Groma archive changed since validation"
  exit 1
fi
printf '%s  %s\n' "$checksum" "$tmp/$archive" | sha256sum -c -
mkdir -p "$GITHUB_WORKSPACE/toolkit/bin"
# The workflows always call toolkit/bin/groma-deploy, whichever program it is.
binary="$GITHUB_WORKSPACE/toolkit/bin/groma-deploy"
# Extract only the regular executable, never archive paths or links.
python3 - "$tmp/$archive" "$binary" "$program" <<'PY'
import os
import shutil
import sys
import tarfile
with tarfile.open(sys.argv[1], "r:gz") as archive:
    matches = [entry for entry in archive if entry.name in (sys.argv[3], "./" + sys.argv[3])]
    if len(matches) != 1 or not matches[0].isfile() or not 0 < matches[0].size <= 256 * 1024 * 1024:
        raise SystemExit("Invalid Groma release binary")
    with archive.extractfile(matches[0]) as source, open(sys.argv[2], "xb") as target:
        shutil.copyfileobj(source, target)
    os.chmod(sys.argv[2], 0o700)
PY
[[ "$("$binary" version)" == "${tag#v}" ]]
[[ "$("$binary" --revision)" == "$ref" ]]
printf 'revision=%s\nchecksum=%s\nservices=%s\n' "$ref" "$checksum" "$services" >> "$GITHUB_OUTPUT"
printf 'Installed %s %s\n' "$program" "$ref"
