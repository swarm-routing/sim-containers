#!/usr/bin/env bash
# Copyright (c) 2026 Daniel Joppi (https://github.com/swarm-routing)
# SPDX-License-Identifier: MIT OR GPL-2.0-only
#
# Run every test stage against one image, from the runner (or a workstation):
#
#   test/run.sh [--stages a,b,...] [--unit-shard i/N] <image-ref>
#
# With no option it runs every stage, in order: labels, security, structure,
# profile, smoke, integration, patches, unit, protocol. `patches`
# (test/patches.sh) proves a patched image's record and patches and that a
# stock image carries none (docs/adr/0002-patched-image-variant.md). `protocol` (test/protocol.sh)
# checks an ns3-protocol-dev image (publish-protocol-images.yml) and says SKIP
# on an ns3-dev image. That is what local runs, fork PRs and
# on-demand builds do. --stages runs only the named ones (same order);
# --unit-shard i/N makes the unit stage run shard i of N of its group, as
# listed in test/ns3-suites.txt (sim-containers#86). The pipeline splits an
# image's tests into parallel jobs this way, each on the same digest, and
# promotes the digest only when every job passed; the shards of a group must
# cover it exactly, or the unit stage fails.
#
# <image-ref> is the image built in the same pipeline run, addressed by its
# digest (ghcr.io/...@sha256:...) or, for a fork PR that cannot push, the
# image the build step loaded locally. Never a rolling tag: what is tested is
# what gets tagged (sim-containers#37). Each stage runs in a fresh container
# with this repository mounted read-only at /src, so no stage sees another's
# changes and the image itself is never modified.
#
# EXPECT_VERSION, EXPECT_PROFILE, EXPECT_OS (the pipeline's matrix entry),
# EXPECT_REVISION (the commit that built it) and EXPECT_BUILD_RUN (the run)
# are passed to the stages that compare against them; unset, those
# comparisons are skipped and say so. So are EXPECT_VARIANT (stock|patched),
# EXPECT_PATCHES and EXPECT_SIM_TOOLS_COMMIT (the matrix entry's `variant`,
# `patches` and `sim_tools_commit`; empty on a stock entry), and, for the
# `labels` stage, EXPECT_REF_NAME, EXPECT_BASE_NAME and EXPECT_BASE_DIGEST.
# EXPECT_IMAGE=ns3-protocol-dev makes that stage expect the protocol image's
# own title, url and version (publish-protocol-images.yml).
#
# UNIT_SET=full|light picks the unit stage's group in test/ns3-suites.txt;
# unset (a local run, a push to main, a schedule or dispatch run), the
# profile picks it (test/unit.sh). The pipeline sets it to `light` only on a
# pull request, for the Debian, slim and Alpine images (sim-containers#87).
#
# UNIT_PR=1 (set by the pipeline on a pull request only) makes the unit stage
# leave out the suites on test/ns3-suites.txt's `main-only` line and say so;
# unset, they run. Promotion happens only on main, where they always run, so
# every published image is tested with them (sim-containers#86, #87).
#
# The same stages run for every image the pipeline builds: the supported
# release and on-demand older releases alike (sim-containers#36). A stage that
# cannot apply to a release says SKIP (<reason>); it never passes silently.
set -euo pipefail

all_stages="labels security structure profile smoke integration patches unit protocol"
usage() { echo "usage: $0 [--stages a,b,...] [--unit-shard i/N] <image-ref>" >&2; exit 2; }
stages=$all_stages
unit_shard=""
while [ $# -gt 1 ]; do
    case "$1" in
        --stages) [ $# -gt 2 ] || usage; stages=${2//,/ }; shift 2 ;;
        --unit-shard) [ $# -gt 2 ] || usage; unit_shard=$2; shift 2 ;;
        *) usage ;;
    esac
done
[ $# -eq 1 ] || usage
for s in $stages; do
    case " $all_stages " in *" $s "*) ;; *) echo "test/run.sh: unknown stage '$s' (stages: $all_stages)" >&2; exit 2 ;; esac
done
if [ -n "$unit_shard" ] && ! [[ "$unit_shard" =~ ^[1-9][0-9]*/[1-9][0-9]*$ ]]; then
    echo "test/run.sh: --unit-shard takes i/N, not '$unit_shard'" >&2; exit 2
fi
image=$1
repo=$(cd "$(dirname "$0")/.." && pwd)
repo_dir=$repo  # labels() uses `repo` for the GitHub URL
summary=${GITHUB_STEP_SUMMARY:-/dev/null}

notes=$(mktemp)
times=$(mktemp)
unitset=$(mktemp)
print_notes() {
    if [ -s "$unitset" ]; then
        { echo; echo "Unit set that ran: $(cat "$unitset")"; } >> "$summary"
    fi
    if [ -s "$times" ]; then
        { echo; echo "Slowest unit suites (s):"; echo; echo '```'; cat "$times"; echo '```'; } >> "$summary"
    fi
    [ -s "$notes" ] || return 0
    { echo; echo "Notes (expected failures and skips):"; echo; sed 's/^/- /' "$notes"; } >> "$summary"
}
trap print_notes EXIT

stage() {
    local name=$1; shift
    local start rc out
    start=$(date +%s)
    out=$(mktemp)
    echo "::group::stage: $name"
    set +e
    "$@" 2>&1 | tee "$out"
    rc=${PIPESTATUS[0]}
    set -e
    echo "::endgroup::"
    grep -E '^ *(XFAIL|SKIP) ' "$out" | sed "s/^ */[$name] /" >> "$notes" || true
    grep -E '^ *TIME ' "$out" | head -15 | sed 's/^ *TIME *//' >> "$times" || true
    # unit.sh names the group it resolved and why: "unit: <group> group (<why>): <modules>".
    # shellcheck disable=SC2016  # the backticks are Markdown, not a command
    sed -nE 's/^unit: ([a-z]+) group \((.*)\): .*/`\1` (\2)/p' "$out" | head -1 >> "$unitset" || true
    rm -f "$out"
    local took=$(( $(date +%s) - start ))
    if [ "$rc" -eq 0 ]; then
        echo "| $name | pass | ${took} s |" >> "$summary"
        echo "test/run.sh: stage $name passed (${took} s)"
    else
        echo "| $name | **FAIL** (exit $rc) | ${took} s |" >> "$summary"
        echo "test/run.sh: stage $name FAILED (exit $rc)" >&2
        exit "$rc"
    fi
}

in_image() {
    docker run --rm -v "$repo:/src:ro" \
        -e EXPECT_VERSION="${EXPECT_VERSION:-}" -e EXPECT_PROFILE="${EXPECT_PROFILE:-}" \
        -e EXPECT_OS="${EXPECT_OS:-}" -e UNIT_SET="${UNIT_SET:-}" -e UNIT_SHARD="$unit_shard" -e UNIT_PR="${UNIT_PR:-}" \
        -e EXPECT_VARIANT="${EXPECT_VARIANT:-}" -e EXPECT_PATCHES="${EXPECT_PATCHES:-}" \
        -e EXPECT_SIM_TOOLS_COMMIT="${EXPECT_SIM_TOOLS_COMMIT:-}" \
        "$image" "$@"
}

# OCI labels, read from the image config on the runner (sim-containers#39);
# then, for an image addressed by digest in a registry (the pipeline's
# candidate), the index annotations the build sets from the same values: the
# registry's package page reads them, and promote copies the index as it is.
# The 14 keys the OCI image spec v1.1.1 pre-defines (annotations.md) must all
# be there, none empty, expected value or not (#269, #270).
OCI_KEYS="created authors url documentation source version revision vendor licenses ref.name title description base.digest base.name"
labels() {
    local fails=0 key want got repo="https://github.com/swarm-routing/sim-containers"
    local title="" description="" raw patches="" commit="" created="" pair
    local p=${EXPECT_PATCHES:-} url=$repo doc="$repo#which-image" version=${EXPECT_VERSION:-}
    if [ "${EXPECT_IMAGE:-ns3-dev}" = ns3-protocol-dev ]; then
        title=ns3-protocol-dev; version=${EXPECT_REF_NAME:-}
        url="$repo#the-protocol-ci-image-ns3-protocol-dev"; doc=$url
    elif [ -n "${EXPECT_VERSION:-}" ] && [ -n "${EXPECT_PROFILE:-}" ] && [ -n "${EXPECT_OS:-}" ]; then
        title="ns3-dev ${EXPECT_VERSION} ${EXPECT_PROFILE}${p:+-patched} (${EXPECT_OS})"
        description="ns-3 ${EXPECT_VERSION} ${EXPECT_PROFILE} profile on ${EXPECT_OS}${p:+, patched ($p)}: a warm Ninja build for swarm-routing contrib modules"
    fi
    # docs/adr/0002: `none` on a stock image, the patch set and sim-tools commit on a patched one.
    if [ -n "${EXPECT_VARIANT:-}" ]; then
        patches=${p:-none}; commit=${EXPECT_SIM_TOOLS_COMMIT:-none}
    fi
    # The commit's time, when this checkout has the commit (CI's does).
    if [ -n "${EXPECT_REVISION:-}" ]; then
        created=$(TZ=UTC0 git -C "$repo_dir" show -s --date=format-local:%Y-%m-%dT%H:%M:%SZ --format=%cd "$EXPECT_REVISION" 2>/dev/null) || created=""
    fi
    for pair in "org.opencontainers.image.source=$repo" \
                "org.opencontainers.image.url=$url" \
                "org.opencontainers.image.documentation=$doc" \
                "org.opencontainers.image.authors=swarm-routing (https://github.com/swarm-routing)" \
                "org.opencontainers.image.created=$created" \
                "org.opencontainers.image.ref.name=${EXPECT_REF_NAME:-}" \
                "org.opencontainers.image.base.name=${EXPECT_BASE_NAME:-}" \
                "org.opencontainers.image.base.digest=${EXPECT_BASE_DIGEST:-}" \
                "org.opencontainers.image.vendor=swarm-routing" \
                "org.opencontainers.image.title=$title" \
                "org.opencontainers.image.description=$description" \
                "org.opencontainers.image.licenses=GPL-2.0-only" \
                "org.opencontainers.image.version=$version" \
                "io.github.swarm-routing.ns3.profile=${EXPECT_PROFILE:-}" \
                "io.github.swarm-routing.ns3.base=${EXPECT_OS:-}" \
                "io.github.swarm-routing.ns3.patches=$patches" \
                "io.github.swarm-routing.sim-tools.commit=$commit" \
                "org.opencontainers.image.revision=${EXPECT_REVISION:-}" \
                "io.github.swarm-routing.build-run=${EXPECT_BUILD_RUN:-}"; do
        key=${pair%%=*}; want=${pair#*=}
        got=$(docker image inspect --format "{{ index .Config.Labels \"$key\" }}" "$image")
        if [ -z "$want" ]; then
            echo "  SKIP  $key=$got (nothing to compare)"
        elif [ "$got" = "$want" ]; then
            echo "  ok    $key=$got"
        else
            echo "  FAIL  $key='$got', expected '$want'" >&2; fails=$((fails + 1))
        fi
    done
    for key in $OCI_KEYS; do
        got=$(docker image inspect --format "{{ index .Config.Labels \"org.opencontainers.image.$key\" }}" "$image")
        [ -n "$got" ] || { echo "  FAIL  org.opencontainers.image.$key is missing or empty" >&2; fails=$((fails + 1)); }
    done
    case "$image" in
        *@sha256:*) ;;
        *) echo "  SKIP  index annotations (a local image, not a registry digest)"; [ "$fails" -eq 0 ]; return ;;
    esac
    raw=$(docker buildx imagetools inspect --raw "$image") || { echo "  FAIL  cannot read the manifest of $image" >&2; return 1; }
    for key in $OCI_KEYS; do
        key="org.opencontainers.image.$key"
        want=$(docker image inspect --format "{{ index .Config.Labels \"$key\" }}" "$image")
        got=$(KEY="$key" python3 -c 'import json,os,sys; m=json.load(sys.stdin); print((m.get("annotations") or {}).get(os.environ["KEY"], "") if "manifests" in m else "<not an index>")' <<<"$raw")
        if [ -n "$want" ] && [ "$got" = "$want" ]; then
            echo "  ok    index annotation $key=$got"
        else
            echo "  FAIL  index annotation $key='$got', expected the label '$want'" >&2; fails=$((fails + 1))
        fi
    done
    [ "$fails" -eq 0 ]
}

# Security (sim-containers#38, #30), on the host with a digest-pinned Trivy.
# Gates: fixable vulnerabilities of MEDIUM or higher (the maintainer's
# threshold), any secret in the image (files, and ENV/history in its config), HIGH+ Dockerfile misconfigurations
# except the ones accepted with a reason in .trivyignore. Behind a
# TLS-intercepting proxy set TRIVY_CA to its CA bundle. TRIVY_CACHE (default
# $RUNNER_TEMP/trivy-cache) is Trivy's cache directory; the pipeline restores
# the vulnerability DB and checks bundle its resolve job fetched into it and
# sets TRIVY_SKIP_DB_UPDATE=true and TRIVY_SKIP_CHECK_UPDATE=true, which are
# passed to Trivy, so a test job downloads neither (#86, #87). Unset, Trivy
# fetches whatever is missing or stale, as it always did.
TRIVY=ghcr.io/aquasecurity/trivy:0.76.1@sha256:790fd66d1697395d8693d1acaa1ea702406a20f109b6fc7bac8db623eca6c06c
trivy() {
    local cache=${TRIVY_CACHE:-${RUNNER_TEMP:-/tmp}/trivy-cache} extra=()
    mkdir -p "$cache"
    if [ -n "${TRIVY_CA:-}" ]; then extra+=(-e SSL_CERT_FILE=/ca.crt -v "$TRIVY_CA:/ca.crt:ro"); fi
    if [ -n "${HTTPS_PROXY:-}" ]; then extra+=(-e HTTPS_PROXY); fi
    for v in TRIVY_SKIP_DB_UPDATE TRIVY_SKIP_CHECK_UPDATE; do
        if [ -n "${!v:-}" ]; then extra+=(-e "$v"); fi
    done
    docker run --rm --network host -v /var/run/docker.sock:/var/run/docker.sock \
        -v "$cache:/root/.cache" -v "$repo:/repo:ro" "${extra[@]}" "$TRIVY" "$@"
}
security() {
    local fails=0
    echo "security: vulnerabilities (fixable, MEDIUM or higher)"
    if trivy image --quiet --scanners vuln --ignore-unfixed --severity MEDIUM,HIGH,CRITICAL \
        --exit-code 1 --format table "$image"; then
        echo "  ok    no fixable MEDIUM/HIGH/CRITICAL vulnerability"
    else
        echo "  FAIL  fixable vulnerabilities above (rebuild with refreshed packages, #27)" >&2; fails=$((fails + 1))
    fi
    echo "security: secrets"
    if trivy image --quiet --scanners secret --image-config-scanners secret --exit-code 1 --format table "$image"; then
        echo "  ok    no secret in the image"
    else
        echo "  FAIL  secrets found in the image" >&2; fails=$((fails + 1))
    fi
    echo "security: Dockerfile misconfigurations (HIGH or higher, .trivyignore applied)"
    if trivy config --quiet --severity HIGH,CRITICAL --exit-code 1 \
        --ignorefile /repo/.trivyignore /repo/docker; then
        echo "  ok    no HIGH/CRITICAL misconfiguration outside .trivyignore"
    else
        echo "  FAIL  Dockerfile misconfigurations above" >&2; fails=$((fails + 1))
    fi
    [ "$fails" -eq 0 ]
}

{
    echo "### Tests on \`$image\`"
    echo
    if [ "$stages" != "$all_stages" ] || [ -n "$unit_shard" ]; then
        echo "Part of the image's tests: stages \`${stages// /,}\`${unit_shard:+, unit shard \`$unit_shard\`} (the other jobs of this run test the same digest)"
        echo
    fi
    echo "| Stage | Result | Time |"
    echo "|---|---|---|"
} >> "$summary"

for s in $stages; do
    case "$s" in
        labels|security) stage "$s" "$s" ;;
        # No "/" in a stage name: it goes into a sed replacement.
        unit) stage "unit${unit_shard:+ (shard ${unit_shard%/*} of ${unit_shard#*/})}" in_image bash /src/test/unit.sh ;;
        *) stage "$s" in_image bash "/src/test/$s.sh" ;;
    esac
done
