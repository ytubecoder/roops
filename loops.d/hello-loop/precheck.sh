#!/usr/bin/env bash
# loops.d/hello-loop/precheck.sh — the installed pilot. Scans the fixture
# "world" (world/*.md, checked into this loop dir), prints a compact per-file
# summary, and writes the whole report itself (script-authored contract,
# docs/INTERFACES.md §4.1 step 4a), so the engine is not invoked. It is the
# daily proof that the script path works end to end; examples/hello-loop keeps
# the engine-interpreted version as the regression fixture. Never touches
# anything outside this loop directory; never makes a network call.
#
# The runner cd's into this loop dir before exec'ing this script (§4.1), so
# "world" below is always relative to it.
set -euo pipefail

WORLD_DIR="world"
CONTRACT=(python3 "${LOOPS_ROOT:?LOOPS_ROOT required}/bin/script_contract.py" write)

if [ ! -d "$WORLD_DIR" ]; then
  echo "world: MISSING (no $WORLD_DIR/ directory found)"
  "${CONTRACT[@]}" --status alert --status-reason world_missing \
    --headline "world directory is missing" \
    --report "The fixture directory $WORLD_DIR/ was not found, so nothing was scanned." \
    --metrics-json '{"world.files": 0, "world.todo_files": 0}'
  exit 0
fi

shopt -s nullglob
files=("$WORLD_DIR"/*.md)
shopt -u nullglob

total=${#files[@]}
todo_count=0
findings=()
clean=()

echo "world files: $total"
for f in ${files[@]+"${files[@]}"}; do
  name="$(basename "$f")"
  if grep -q '^TODO:' "$f"; then
    todo_count=$((todo_count + 1))
    line="$(grep '^TODO:' "$f" | head -n1)"
    echo "- ${name}: TODO present — ${line}"
    # finding_id = <file name without extension>:has-todo (stable; never the TODO text).
    findings+=(--finding "${name%.md}:has-todo|warn|${name%.md} has an open TODO|${name}: ${line//|/ }")
  else
    echo "- ${name}: clean"
    clean+=("$name")
  fi
done
echo "world.todo_files: $todo_count"

if [ "$todo_count" -eq 0 ]; then
  status=ok; reason=world_clean
elif [ "$todo_count" -eq "$total" ]; then
  status=alert; reason=todo_files_present
else
  status=warn; reason=todo_files_present
fi
clean_note="no file is clean"
[ "${#clean[@]}" -gt 0 ] && clean_note="clean: ${clean[*]}"
"${CONTRACT[@]}" --status "$status" --status-reason "$reason" \
  --headline "$todo_count of $total world files have an open TODO" \
  --report "$todo_count of $total world files have an open TODO; $clean_note." \
  --metrics-json "$(printf '{"world.files": %d, "world.todo_files": %d}' "$total" "$todo_count")" \
  ${findings[@]+"${findings[@]}"}
