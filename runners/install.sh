#!/usr/bin/env bash
# Run as the owner of the GitHub runner services on each Fedora host.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
case "${1:-}" in
  MINI) expected=agawam-fedora-macmini ;;
  BOOK) expected=fedora-bp-agawam ;;
  *) echo 'Usage: bash install.sh MINI|BOOK [max-jobs]' >&2; exit 2 ;;
esac
[[ "$(hostname -s)" == "$expected" ]] || { echo "Expected $expected" >&2; exit 1; }
limit=${2:-2}
[[ $limit =~ ^([1-9]|[12][0-9]|3[0-2])$ ]] || exit 2
systemctl --user show-environment >/dev/null
gh auth status --hostname github.com >/dev/null
dest="$HOME/.local/share/agawam-capacity"
units="$HOME/.config/systemd/user"
mkdir -p "$dest" "$units"
# Discover private repositories owned by the signed-in account or its organizations.
# Only register a heartbeat where this named runner actually exists.
gh api --paginate 'user/repos?affiliation=owner,organization_member&per_page=100' \
  --jq '.[] | select((.owner.login=="lnyousif" or .owner.login=="Lamassau") and .private and .permissions.admin and (.archived|not)) | .full_name' > "$dest/candidates"
name=MacMini-Fedora-Agawam
if [[ "$1" == BOOK ]]; then name=Macbook-Fedora-Agawam; fi
: > "$dest/registered"
while read -r repo; do
  inventory=$(gh api "repos/$repo/actions/runners?per_page=100")
  id=$(jq -r --arg n "$name" '.runners[]|select(.name==$n)|.id' <<<"$inventory")
  [[ -n $id ]] || continue
  [[ $id =~ ^[0-9]+$ ]] || exit 1
  if ! jq -e --arg n "$name" '.runners[]|select(.name==$n)|any(.labels[]; .name==$n)' <<<"$inventory" >/dev/null; then
    gh api -X POST "repos/$repo/actions/runners/$id/labels" -f "labels[]=$name" >/dev/null
  fi
  echo "$repo" >> "$dest/registered"
done < "$dest/candidates"
[[ -s $dest/registered ]] || { echo "No matching private runners for $name"; exit 1; }
if [[ "$1" == BOOK ]]; then
  hook="$HOME/.local/share/github-actions/admin/wait-for-slot.sh"
  [[ -f "$hook" && ! -L "$hook" ]] || { echo "Cannot find $hook"; exit 1; }
  if ! grep -q 'Serialize repository jobs until the previous GitHub worker exits\|agawam-slots' "$hook"; then
    echo 'Unknown hook version. Inspect before replacing.' >&2; exit 1
  fi
  cp -pn "$hook" "$hook.before-local-first"
  sed "s/get('AGAWAM_MAX_JOBS', '2')/get('AGAWAM_MAX_JOBS', '$limit')/" wait-for-slot.sh > "$hook.new"
  chmod 700 "$hook.new"
  mv "$hook.new" "$hook"
fi
install -m 600 publish.py "$dest/publish.py"
mv "$dest/registered" "$dest/repos"
cat > "$units/agawam-capacity.service" <<UNIT
[Unit]
Description=Publish availability of this host's GitHub runners
[Service]
Type=oneshot
Environment="PATH=$(dirname "$(command -v gh)"):/usr/local/bin:/usr/bin:/bin"
ExecStart=/usr/bin/python3 %h/.local/share/agawam-capacity/publish.py $1 %h/.local/share/agawam-capacity/repos --limit $limit --apply
TimeoutStartSec=100
NoNewPrivileges=yes
UNIT
cat > "$units/agawam-capacity.timer" <<'UNIT'
[Unit]
Description=Refresh GitHub runner capacity
[Timer]
OnStartupSec=30
OnUnitActiveSec=120
AccuracySec=1s
[Install]
WantedBy=timers.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now agawam-capacity.timer
systemctl --user start agawam-capacity.service
systemctl --user list-timers agawam-capacity.timer
