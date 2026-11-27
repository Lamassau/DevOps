#!/usr/bin/env bash
set -euo pipefail

[[ "$GROMA_REPOSITORY" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]]
case "$(uname -m)" in
  x86_64) arch=amd64 ;;
  aarch64) arch=arm64 ;;
  *) echo "::error::Unsupported Groma runner architecture"; exit 1 ;;
esac
archive="groma-linux-$arch.tar.gz"
ref="$GROMA_REF"
if [[ "$ref" == latest ]]; then
  if [[ "$ALLOW_LATEST" != true ]]; then
    echo "::error::This environment requires an exact released Groma revision"
    exit 1
  fi
  tag=$(gh api --paginate "repos/$GROMA_REPOSITORY/releases?per_page=100" |
    jq -rs --arg archive "$archive" '[.[][] | select(.draft == false and .published_at != null and (.tag_name | test("^dev-[a-f0-9]{40}$"))) | select(any(.assets[]; .name=="SHA256SUMS") and any(.assets[]; .name==$archive))] | sort_by(.published_at) | last | .tag_name // empty')
  ref="${tag#dev-}"
fi
if [[ ! "$ref" =~ ^[a-f0-9]{40}$ ]]; then
  echo "::error::Groma ref must be a published 40-character revision (or latest in dev)"
  exit 1
fi

tag="dev-$ref"
tmp=$(mktemp -d "$RUNNER_TEMP/groma-release.XXXXXX")
trap 'unlink "$tmp/SHA256SUMS" 2>/dev/null || true; unlink "$tmp/$archive" 2>/dev/null || true; rmdir "$tmp" 2>/dev/null || true' EXIT
gh release download "$tag" --repo "$GROMA_REPOSITORY" --pattern SHA256SUMS --pattern "$archive" --dir "$tmp"
checksum=$(awk -v name="$archive" 'NF==2 && ($2==name || $2=="*"name) {print $1}' "$tmp/SHA256SUMS")
[[ "$checksum" =~ ^[a-f0-9]{64}$ ]]
if [[ -n "$EXPECTED_CHECKSUM" && "$checksum" != "$EXPECTED_CHECKSUM" ]]; then
  echo "::error::Groma archive changed since validation"
  exit 1
fi
printf '%s  %s\n' "$checksum" "$tmp/$archive" | sha256sum -c -
mkdir -p "$GITHUB_WORKSPACE/toolkit/bin"
# Extract only the regular executable, never archive paths or links.
python3 - "$tmp/$archive" "$GITHUB_WORKSPACE/toolkit/bin/groma" <<'PY'
import os
import shutil
import sys
import tarfile
with tarfile.open(sys.argv[1], "r:gz") as archive:
    matches = [entry for entry in archive if entry.name in ("groma", "./groma")]
    if len(matches) != 1 or not matches[0].isfile() or not 0 < matches[0].size <= 256 * 1024 * 1024:
        raise SystemExit("Invalid Groma release binary")
    with archive.extractfile(matches[0]) as source, open(sys.argv[2], "xb") as target:
        shutil.copyfileobj(source, target)
    os.chmod(sys.argv[2], 0o700)
PY
binary="$GITHUB_WORKSPACE/toolkit/bin/groma"
[[ "$("$binary" version)" == "dev-$ref" ]]
printf 'revision=%s\nchecksum=%s\n' "$ref" "$checksum" >> "$GITHUB_OUTPUT"
printf 'Installed Groma %s\n' "$ref"
