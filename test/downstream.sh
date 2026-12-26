#!/usr/bin/env bash
# Copyright (c) 2026 Daniel Joppi (https://github.com/swarm-routing)
# SPDX-License-Identifier: MIT OR GPL-2.0-only
#
# Downstream canary (#44): build and test every org ns-3 contrib module listed
# in test/downstream.txt on one image:
#
#   test/downstream.sh <image-ref>     run the canary
#   test/downstream.sh --check         validate test/downstream.txt (no docker)
#
# <image-ref> is the candidate digest the pipeline just tested with
# test/run.sh. `latest-*` moves only when every consumer passes here, so a
# release that breaks the org's modules (#35: ns-3.49's AODV hung
# AntHocNet's CI for hours) is found while `latest` still points at the
# previous good digest.
#
# The list's `gate` column is this script's own: `gating` or `advisory`
# (#215). An advisory consumer is built and tested like any other, but its
# failure alone passes (exit 0, a warning); DOWNSTREAM_FAILED then gets its
# line with the reason marked `advisory:`. A failure that names no consumer
# (a clone, docker) and a run that was cut short still fail.
#
# The work is swarm-routing/.github's tools/downstream/downstream.sh (moved
# there from here, swarm-routing/.github#482), the script a library's release
# dry run also runs on its consumers, so the two checks share one code path;
# its header documents the list's columns, the Ubuntu-debug-only rule, the
# budget (DOWNSTREAM_BUDGET) and DOWNSTREAM_FAILED. It is found at
# ORG_TOOLS_DIR (the workflow checks swarm-routing/.github out there), else in
# ../.github next to this checkout, else in the clone `make org-tools` keeps at
# the commit .github/org-sync.lock pins.
set -euo pipefail

# One argument: the org script would take a second one as its list, past the
# gate column's check below. Another list is DOWNSTREAM_FILE.
[ $# -eq 1 ] || {
    echo "usage: $0 <image-ref> | --check (another list: DOWNSTREAM_FILE=LIST)" >&2
    exit 2
}

repo=$(cd "$(dirname "$0")/.." && pwd)
org=${ORG_TOOLS_DIR:-$repo/../.github}
if [ -z "${ORG_TOOLS_DIR:-}" ] && [ ! -f "$org/tools/downstream/downstream.sh" ]; then
    org=${ORG_DIR:-$HOME/.cache/swarm-routing/dotgithub}
    make -s -C "$repo" org-tools ORG_DIR="$org" >&2
fi
script=$org/tools/downstream/downstream.sh
[ -f "$script" ] || {
    echo "downstream: $script not found: check swarm-routing/.github out next to this repository, or set ORG_TOOLS_DIR" >&2
    exit 2
}
list=${DOWNSTREAM_FILE:-$repo/test/downstream.txt}
failed=${DOWNSTREAM_FAILED:-/dev/null}
export DOWNSTREAM_TITLE=${DOWNSTREAM_TITLE:-Downstream canary}

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
# The org script's list has no gate column: check it, note the advisory
# consumers, and hand over the other columns.
export DOWNSTREAM_FILE=$tmp/downstream.txt DOWNSTREAM_FAILED=$tmp/failed
: > "$DOWNSTREAM_FAILED"
awk -F'|' -v list="$list" -v advisory="$tmp/advisory" '
    BEGIN { OFS = FS; printf "" > advisory }
    /^[[:space:]]*(#|$)/ { print; next }
    {
        name = $1; gate = $4
        gsub(/[[:space:]]/, "", name); gsub(/^[[:space:]]+|[[:space:]]+$/, "", gate)
        if (NF != 8) { bad = 1; printf "%s:%d: %d columns, not 8\n", list, NR, NF > "/dev/stderr"; next }
        if (gate != "gating" && gate != "advisory") {
            bad = 1; printf "%s:%d: gate \"%s\" is not gating or advisory\n", list, NR, gate > "/dev/stderr"; next
        }
        if (gate == "advisory") print name > advisory
        print $1, $2, $3, $5, $6, $7, $8
    }
    END { exit bad }' "$list" > "$DOWNSTREAM_FILE"

rc=0
bash "$script" "$@" || rc=$?
if [ "${1:-}" = --check ]; then
    [ "$rc" -ne 0 ] || echo "advisory: $(paste -sd' ' "$tmp/advisory" | grep . || echo none); every other consumer gates latest-*"
    exit "$rc"
fi

gating=0
while read -r name src reason; do
    if grep -qxF -- "$name" "$tmp/advisory"; then
        echo "::warning::downstream: $name failed ($reason); advisory, it does not hold latest-*"
        echo "$name is advisory: its failure does not hold \`latest-*\`" >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
        reason="advisory: $reason"
    else
        gating=$((gating + 1))
    fi
    echo "$name $src $reason" >> "$failed"
done < "$DOWNSTREAM_FAILED"
# Only advisory consumers failed: the canary passes. The org script ends with
# 1 when consumers failed; any other status (143: terminated) means that it
# stopped early, perhaps before a gating consumer ran, and stays a failure.
if [ "$rc" -eq 1 ] && [ "$gating" -eq 0 ] && [ -s "$DOWNSTREAM_FAILED" ]; then rc=0; fi
exit "$rc"
