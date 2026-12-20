#!/usr/bin/env bash
# dapodcast-mamori/precheck.sh — the job (type=watchdog). Exit 0 = silent green.
# Uses a dedicated clone that never holds local work, so it hard-resets to
# origin/main each run. Commits touch only backups/production/ (no site file),
# so they need no deploy.
#
# On failure this script names the step that failed and writes the finding
# itself (INTERFACES §4.1 step 4a), so the engine is not invoked; prompt.md is
# the fallback for a run with no contract file.
set -uo pipefail
REPO="${DAPODCAST_BACKUP_ROOT:-$HOME/projects/dapodcast-backup}"
export PATH="$HOME/.local/node/bin:$PATH" GIT_TERMINAL_PROMPT=0
# Production is the firstparty studio on this host since CR-86 (Cloudflare retired).
export REVIEW_STATE_URL="${REVIEW_STATE_URL:-http://127.0.0.1:8934/api/review/state}"
ERR="$(mktemp "${TMPDIR:-/tmp}/mamori-err.XXXXXX")"
trap 'rm -f "$ERR"' EXIT

# fail <step> <likely cause> — print the failing line, write the finding, exit 1.
fail() {
  local step="$1" cause="$2" quote
  quote="$(tail -n 5 "$ERR" 2>/dev/null | tr '\n|' '  ' | cut -c1-400)"
  echo "fatal: $step failed"
  [ -n "$quote" ] && echo "$quote"
  python3 "${LOOPS_ROOT:?LOOPS_ROOT required}/bin/script_contract.py" write \
    --status warn --status-reason backup_failed \
    --headline "Production backup failed: $step" \
    --report "The backup stopped at: $step. Likely cause: $cause. The last good backup in git is untouched; the next run retries on its own." \
    --finding "backup-failed:production|warn|Production backup failed|$step failed. Likely cause: $cause.${quote:+ Output: $quote}" || true
  exit 1
}

cd "$REPO" 2>"$ERR" || fail "opening the backup clone" "the clone at $REPO is missing"
command -v node >/dev/null 2>&1 || fail "finding node" "node is not installed on this host"
git fetch -q origin 2>"$ERR" || fail "git fetch" "GitHub is unreachable or the credential was refused"
git reset -q --hard origin/main 2>"$ERR" || fail "git reset" "the clone is damaged"
result="$(node tools/backup-production.mjs 2>"$ERR")" \
  || fail "reading the production state" "the production API is unreachable, or it returned malformed state, which is refused so the good backup is kept"
if [ "$result" = unchanged ]; then echo "backup unchanged"; exit 0; fi
summary="$(node -e 'const s=require("./backups/production/review-state.json");console.log(s.feedback.length+" notes, review revision "+s.rev)' 2>"$ERR")" \
  || fail "reading the new backup file" "the backup tool wrote malformed state"
git add backups/production 2>"$ERR" || fail "git add" "the clone is damaged"
git commit -q -m "Backup production review state: $summary" -m "Loop: dapodcast-mamori" 2>"$ERR" \
  || fail "git commit" "nothing to commit or the git identity is not set"
for attempt in 1 2 3; do
  if git push -q origin HEAD:main 2>"$ERR"; then echo "backup committed: $summary"; exit 0; fi
  git fetch -q origin 2>>"$ERR" || true
  if ! git rebase -q origin/main 2>>"$ERR"; then
    git rebase --abort 2>/dev/null || true
    fail "rebasing the backup commit" "origin/main changed the same backup files"
  fi
done
fail "pushing the backup commit (3 attempts)" "GitHub is unreachable or the push credential was refused"
