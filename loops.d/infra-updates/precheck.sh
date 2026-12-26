#!/usr/bin/env bash
# infra-updates/precheck.sh — deterministic gathering step (script->agent pattern).
# Runs on firstparty. Everything that needs llm (its ssh keys to the estate, brew,
# softwareupdate) comes through `bin/probe infra-updates-read`; upstream release dates
# and the CISA KEV feed are fetched here. All of it is read-only except the apt list
# refresh the probe declares. Nothing is installed, ever.
#
# Output: the digest printed by digest.py, already graded against the hold policy
# (~/projects/sysadmin/update-policy.md). Prints nothing when nothing is pending, so
# the runner records skipped-precheck and never invokes the engine (zero tokens).
#
# The hold is counted per VERSION: first-seen.json remembers the day each candidate
# version first appeared, for everything that has no upstream release date.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
HOLD_DAYS="${HOLD_DAYS:-7}"
INPUTS="${OUT_DIR:?OUT_DIR required}/inputs"
mkdir -p "$INPUTS" "$OUT_DIR/loop-data.commit"

"$LOOPS_ROOT/bin/probe" infra-updates-read --out "$OUT_DIR/inputs.tar"
python3 - "$OUT_DIR/inputs.tar" "$INPUTS" "$LOOPS_ROOT/bin" <<'EOF'
import sys
sys.path.insert(0, sys.argv[3])
from probe_core import extract_tar
extract_tar(sys.argv[1], sys.argv[2])
EOF
rm -f "$OUT_DIR/inputs.tar"

# upstream: GitHub releases (unauthenticated, 60 req/h is plenty), plex.tv, CISA KEV
gh_releases() { # gh_releases <owner/repo> -> $INPUTS/gh-<repo>.json
  local repo="$1" f="$INPUTS/gh-${1##*/}.json"
  curl -s -m 20 -H 'Accept: application/vnd.github+json' -H 'User-Agent: infra-updates-loop' \
    "https://api.github.com/repos/$repo/releases?per_page=40" -o "$f" || echo '[]' >"$f"
}
for r in moby/moby docker/compose docker/buildx containerd/containerd tailscale/tailscale caddyserver/caddy \
         immich-app/immich home-assistant/core home-assistant/operating-system home-assistant/supervisor \
         open-webui/open-webui gitroomhq/postiz-app louislam/uptime-kuma; do gh_releases "$r" & done
curl -s -m 20 'https://plex.tv/api/downloads/5.json' -o "$INPUTS/plex.json" || echo '{}' >"$INPUTS/plex.json" &
curl -s -m 60 'https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json' -o "$INPUTS/kev.json" || echo '{}' >"$INPUTS/kev.json" &
wait

exec python3 "$HERE/digest.py" "$INPUTS" --hold-days "$HOLD_DAYS" \
  --first-seen "$LOOPS_ROOT/state/loop-data/infra-updates/first-seen.json" \
  --first-seen-out "$OUT_DIR/loop-data.commit/first-seen.json"
