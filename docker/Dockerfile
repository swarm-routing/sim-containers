# Copyright (c) 2026 Daniel Joppi (https://github.com/swarm-routing)
# SPDX-License-Identifier: MIT OR GPL-2.0-only
#
# Pre-built ns-3 for swarm-routing contrib modules.
#
#   docker build -f docker/Dockerfile \
#       --build-arg NS3_VERSION=3.49 --build-arg BUILD_PROFILE=debug \
#       -t ghcr.io/swarm-routing/ns3-dev:3.49-debug .
#
# The patched variant (docs/adr/0002-patched-image-variant.md) adds
# --build-arg NS3_PATCHES="NS3-005" --build-arg SIM_TOOLS_COMMIT=<SHA>, both
# from tools/ns3_matrix.py (PATCHES, SIM_TOOLS_COMMIT).
#
# NS3_VERSION is the upstream tag without its `ns-` prefix (3.46.1 for a patch
# release). BASE_IMAGE/BASE_OS pick the base; the publish workflow passes them
# from tools/ns3_matrix.py, which holds every base's digest (invariant 13).
#
# BUILD_PROFILE:
#   default    ns-3's own `-d default`: -Os -g with asserts and NS_LOG on. The
#              plain `:<ver>` tag; what a tree configured without `-d` gets.
#   optimized  ns-3's `-d release`: -O3, asserts and NS_LOG compiled out. For
#              benchmark campaigns only. Deliberately NOT `-d optimized`, which
#              adds -march=native -mtune=native: an image built on one runner's
#              CPU can then die with SIGILL on another.
#   debug      `-d debug`: asserts + NS_LOG on. What CI should consume; asserts
#              have caught real bugs (AntHocNet #123).
#   sanitized  `-d debug --enable-sanitizers` (ASan + LSan + UBSan,
#              -fno-sanitize-recover=all).
#
# The tree at /opt/ns-3 is configured once with the exact flags that
# ns3-build-contrib reuses (stored in /opt/ns-3/.swarm-configure.env), so a
# downstream build only compiles the mounted contrib module and its tests: the
# stock libraries' compile commands do not change, Ninja finds them up to date.
# Tests and examples are enabled but filtered to `core` here; the downstream
# configure swaps the filter for its own module, which changes no library flags.

ARG BASE_IMAGE=ubuntu:24.04@sha256:fe81560990fae86dc4743202b2cb4d3df98d0bcf949173cecef15ce1127ef852
FROM ${BASE_IMAGE} AS build

ARG BASE_OS=ubuntu
ARG NS3_VERSION=3.49
ARG BUILD_PROFILE=debug
# Routing-essential modules only; ns-3 resolves their dependencies. `mesh`
# (802.11s/HWMP) is a routing comparator AntHocNet's harness links.
ARG NS3_MODULES="core;network;internet;wifi;mesh;mobility;energy;flow-monitor;applications;point-to-point;csma;aodv;olsr;dsdv;dsr;stats"

ENV DEBIAN_FRONTEND=noninteractive

# Toolchain from the distribution. ubuntu 24.04: gcc-13, CMake 3.28. debian 13
# (and -slim): gcc-14, CMake 3.31. alpine (experimental, musl): bash is needed
# by ns3-build-contrib, samurai provides `ninja`. On debug and sanitized,
# python3-venv (Debian/Ubuntu; Alpine's python3 carries venv) holds gcovr's
# environment, installed below; default and optimized do not get it. On debug
# only, unzip, curl and gnupg (the same names on Alpine): reusable-ns3-ci.yml's
# SonarQube step, which runs on debug, downloads the scanner and checks its
# signature with them, and installs them by apt only when they are missing
# (sim-containers#88). Every ns-3 in the window
# (3.40-3.49) needs CMake >= 3.10..3.25 and C++17..C++23, all covered.
# The base is pinned by digest (invariant 13) and can lag its distribution's
# security archive by days, so the packages already in it are upgraded too
# (#29): the image's security stage fails on any fixable vulnerability. A
# security rebuild of an unchanged Dockerfile passes a new REFRESH (a date or
# run id) to rerun this layer; an unchanged REFRESH keeps the cache.
# Acquire::Retries=0: the base's own apt does the download that installs the
# fix, and CVE-2026-109518 (apt, hard-link reuse) needs a non-zero retry count
# to be exploited over HTTP (Ubuntu's advisory; the default is 3 since Ubuntu
# 22.04 / Debian 12). So apt itself never retries, the update fails hard on
# any fetch error (--error-on=any; without it a failed index is only a warning
# and the install fails minutes later with "has no installation candidate"),
# and the shell retries the update, the upgrade and the install together: 3
# attempts, 10 s then 20 s apart. A package download fails on a mirror reset
# as an index fetch does (the 2026-11-22 OS refresh lost its debian-debug
# image to one, #218), and apt fetches every archive before it unpacks any,
# so a failed attempt installs nothing and the next one starts over (an
# upgrade that already went through is a no-op). apk refetches its index
# inside each --no-cache command, so it has no fetch to retry.
ARG REFRESH=none
# ${venv} and ${sonar} are unquoted on purpose: empty, they make no word.
# hadolint ignore=SC2086
RUN echo "package refresh: ${REFRESH}" \
 && case "${BUILD_PROFILE}" in debug|sanitized) venv=python3-venv ;; *) venv="" ;; esac \
 && case "${BUILD_PROFILE}" in debug) sonar="unzip curl gnupg" ;; *) sonar="" ;; esac \
 && if command -v apt-get >/dev/null; then \
        for delay in 10 20 0; do \
            apt-get -o Acquire::Retries=0 update --error-on=any \
             && apt-get -o Acquire::Retries=0 upgrade -y --no-install-recommends \
             && apt-get -o Acquire::Retries=0 install -y --no-install-recommends \
                    ca-certificates git g++ cmake ninja-build python3 ${venv} ${sonar} make \
             && break; \
            [ "${delay}" -gt 0 ] || exit 1; \
            echo "apt fetch or install failed; retrying in ${delay} s" >&2; sleep "${delay}"; \
        done \
     && rm -rf /var/lib/apt/lists/*; \
    elif command -v apk >/dev/null; then \
        apk upgrade --no-cache \
     && apk add --no-cache bash ca-certificates git g++ cmake samurai python3 make linux-headers ${sonar}; \
    else echo "unsupported base image" >&2; exit 1; fi

# The clone target must not exist yet, so WORKDIR comes after the clone.
RUN git clone --depth 1 --branch "ns-${NS3_VERSION}" \
        https://gitlab.com/nsnam/ns-3-dev.git /opt/ns-3 \
 && rm -rf /opt/ns-3/.git

# The patched variant (docs/adr/0002-patched-image-variant.md; maintainer
# decision 2026-11-25, swarm-routing/sim-tools ADR-0002, #381): NS3_PATCHES
# names sim-tools' self-detecting ns-3 patches (ns3/patches/<ID>/apply.sh),
# applied to the source here, before configure, so the configure line and
# every later step are the stock ones (invariant 10). sim-tools is fetched at
# SIM_TOOLS_COMMIT, a full SHA pinned in tools/ns3_matrix.py (invariant 13),
# by commit, and the checkout must be exactly that commit; nothing is
# vendored here. Each apply.sh decides from the source (applied, or skipped:
# already patched, no bug, no module) and prints one "<ID>: ..." line; any
# other exit fails the build (exit 1: the bug is there but the patch does
# not fit). The patch directories go to /usr/local/share/ns3-patches/<ID>
# (the patch, apply.sh, the reproducer: test/patches.sh proves the image
# with them), and /opt/ns-3/.swarm-patches records what ran: the patch set,
# the sim-tools commit, which applied, which skipped, and apply.sh's lines.
# A stock image (NS3_PATCHES empty, the default) gets neither, and this
# step changes nothing in it.
ARG NS3_PATCHES=""
ARG SIM_TOOLS_COMMIT=""
ARG SIM_TOOLS_REPO=https://github.com/swarm-routing/sim-tools
# ${NS3_PATCHES} is unquoted on purpose in the loop: one word per patch ID.
# hadolint ignore=SC2086
RUN if [ -z "${NS3_PATCHES}" ]; then \
        [ -z "${SIM_TOOLS_COMMIT}" ] || { echo "SIM_TOOLS_COMMIT without NS3_PATCHES" >&2; exit 1; }; \
        echo "stock ns-3: no patch"; exit 0; \
    fi \
 && case "${SIM_TOOLS_COMMIT}" in *[!0-9a-f]*) false ;; *) [ "${#SIM_TOOLS_COMMIT}" -eq 40 ] ;; esac \
        || { echo "SIM_TOOLS_COMMIT='${SIM_TOOLS_COMMIT}' is not a full commit SHA" >&2; exit 1; } \
 && st=$(mktemp -d) \
 && git -C "$st" init -q \
 && git -C "$st" fetch -q --depth 1 "${SIM_TOOLS_REPO}" "${SIM_TOOLS_COMMIT}" \
 && git -C "$st" checkout -q --detach FETCH_HEAD \
 && got=$(git -C "$st" rev-parse HEAD) \
 && { [ "$got" = "${SIM_TOOLS_COMMIT}" ] \
        || { echo "sim-tools checkout is $got, pinned ${SIM_TOOLS_COMMIT}" >&2; exit 1; }; } \
 && applied="" && skipped="" && log="" \
 && for id in ${NS3_PATCHES}; do \
        dir="/usr/local/share/ns3-patches/${id}" \
     && { [ -f "$st/ns3/patches/${id}/apply.sh" ] \
            || { echo "${id}: no ns3/patches/${id}/apply.sh in sim-tools ${SIM_TOOLS_COMMIT}" >&2; exit 1; }; } \
     && mkdir -p "$dir" && cp -R "$st/ns3/patches/${id}/." "$dir/" \
     && line=$(bash "$dir/apply.sh" /opt/ns-3) \
     && echo "$line" \
     && case "$line" in \
            *" applied") applied="${applied:+$applied }${id}" ;; \
            *": skipped") skipped="${skipped:+$skipped }${id}" ;; \
            *) echo "${id}: apply.sh said neither applied nor skipped: $line" >&2; exit 1 ;; \
        esac \
     && log="${log}# ${line}\n" \
     || exit 1; \
    done \
 && rm -rf "$st" \
 && printf 'NS3_PATCHES="%s"\nSIM_TOOLS_REPO="%s"\nSIM_TOOLS_COMMIT="%s"\nNS3_PATCHES_APPLIED="%s"\nNS3_PATCHES_SKIPPED="%s"\n%b' \
        "${NS3_PATCHES}" "${SIM_TOOLS_REPO}" "${SIM_TOOLS_COMMIT}" "${applied}" "${skipped}" "${log}" \
        > /opt/ns-3/.swarm-patches \
 && cat /opt/ns-3/.swarm-patches

WORKDIR /opt/ns-3

# ${flags} is unquoted on purpose: it holds one or two configure options
# ("-d debug --enable-sanitizers") that must split into separate words, as
# ns3-build-contrib splits NS3_PROFILE_FLAGS.
# hadolint ignore=SC2086
RUN case "${BUILD_PROFILE}" in \
        default)   flags="-d default" ;; \
        optimized) flags="-d release" ;; \
        debug)     flags="-d debug" ;; \
        sanitized) flags="-d debug --enable-sanitizers" ;; \
        *) echo "unknown BUILD_PROFILE=${BUILD_PROFILE}" >&2; exit 1 ;; \
    esac \
 && printf 'NS3_VERSION=%s\nBUILD_PROFILE=%s\nNS3_PROFILE_FLAGS="%s"\nNS3_MODULES="%s"\n' \
        "${NS3_VERSION}" "${BUILD_PROFILE}" "${flags}" "${NS3_MODULES}" > .swarm-configure.env \
 && ./ns3 configure -G Ninja ${flags} --enable-examples --enable-tests \
        --disable-werror --filter-module-examples-and-tests=core \
        --enable-modules="${NS3_MODULES}" \
 && ./ns3 build \
 && ./ns3 show profile

# The unit stage's test libraries (test/unit.sh), pre-built on the profiles
# that run the `full` group of test/ns3-suites.txt, so no test job compiles
# them again (sim-containers#86, #87: ~190 s per debug job, ~640 s on
# sanitized). Its own layer: the build layer above is untouched. It
# reconfigures with the recorded line (invariant 10: only the
# examples/tests filter differs), builds `test-runner` and the test
# libraries it links (no examples), then restores the `core` filter, so the
# tree is configured exactly as before; Ninja keeps the built outputs, and a
# later configure that names these modules (test/unit.sh) finds them up to
# date. NS3_TEST_MODULES must equal the `full` group (tools/test_ns3_matrix.py).
ARG NS3_TEST_MODULES="core;network;internet;mobility;wifi;propagation;aodv;olsr;dsdv;mesh"
# NS3_PROFILE_FLAGS is unquoted on purpose, as in ns3-build-contrib.
# hadolint ignore=SC1091,SC2086
RUN case "${BUILD_PROFILE}" in \
        debug|sanitized) \
            . ./.swarm-configure.env \
         && ./ns3 configure -G Ninja ${NS3_PROFILE_FLAGS} --enable-examples --enable-tests \
                --disable-werror --filter-module-examples-and-tests="${NS3_TEST_MODULES}" \
                --enable-modules="${NS3_MODULES}" \
         && ./ns3 build test-runner \
         && ./ns3 configure -G Ninja ${NS3_PROFILE_FLAGS} --enable-examples --enable-tests \
                --disable-werror --filter-module-examples-and-tests=core \
                --enable-modules="${NS3_MODULES}" ;; \
        *) echo "no pre-built test libraries on the ${BUILD_PROFILE} profile" ;; \
    esac

# After the ns-3 build, so editing the script or the hook never invalidates
# the (long) build layer above.
COPY --chmod=755 docker/scripts/build-contrib.sh /usr/local/bin/ns3-build-contrib
COPY --chmod=644 docker/scripts/swarm-quality.cmake /usr/local/share/ns3-build-contrib/swarm-quality.cmake

# gcovr for `ns3-build-contrib --coverage` reports (reusable-ns3-ci.yml's
# coverage leg uses the image's gcovr and installs one only when it is
# missing), on the profiles CI consumes. Pinned with every dependency's hash
# (docker/gcovr-requirements.txt, compiled from gcovr-requirements.in), binary
# wheels only, in its own venv so it never touches the distribution's Python;
# pip is removed afterwards, since nothing in the image needs it. After the
# ns-3 build, so a gcovr bump never rebuilds ns-3; the configure line is
# untouched (invariant 10).
COPY --chmod=644 docker/gcovr-requirements.txt /usr/local/share/ns3-build-contrib/gcovr-requirements.txt
RUN case "${BUILD_PROFILE}" in \
        debug|sanitized) \
            python3 -m venv /opt/gcovr \
         && PIP_DISABLE_PIP_VERSION_CHECK=1 /opt/gcovr/bin/pip install --no-cache-dir \
                --require-hashes --only-binary=:all: \
                -r /usr/local/share/ns3-build-contrib/gcovr-requirements.txt \
         && /opt/gcovr/bin/pip uninstall -y -q pip \
         && ln -s /opt/gcovr/bin/gcovr /usr/local/bin/gcovr \
         && gcovr --version ;; \
        *) echo "no gcovr on the ${BUILD_PROFILE} profile" ;; \
    esac

ENV NS3_VERSION=${NS3_VERSION} \
    BUILD_PROFILE=${BUILD_PROFILE} \
    BASE_OS=${BASE_OS} \
    NS3DIR=/opt/ns-3

# The sim-containers commit that built the image. Declared here, after every
# build step, so a new commit changes only the image config, not a cached layer.
ARG REVISION=unknown
# The pipeline run that built the image: two runs of one commit would otherwise
# produce byte-identical candidates from the cache, and one run's cleanup
# could delete what the other is still testing (sim-containers#52).
ARG BUILD_RUN=local
# The commit's time (RFC 3339, UTC), never the wall clock: two builds of one
# commit carry the same labels but for BUILD_RUN (#270). A label only, not
# BuildKit's SOURCE_DATE_EPOCH, so a new commit cannot touch a cached layer.
ARG CREATED=unknown
# The image's own versioned tag, and the base it was built on: BASE_IMAGE's
# fully qualified name and its digest (tools/ns3_matrix.py passes all three).
ARG REF_NAME=local
ARG BASE_NAME=unknown
ARG BASE_DIGEST=unknown
# All 14 pre-defined org.opencontainers.image keys (OCI image-spec v1.1.1) are
# set. title and description name the image's ns-3 release, profile and base; the
# same keys go on the image index as annotations at build time
# (publish-images.yml), so the registry's package page shows them and the
# promoted tags, a carbon copy of the tested digest, carry them (test/run.sh
# `labels` checks both). A patched image (NS3_PATCHES set) says so in its
# title and description, and every image names its patch set and the
# sim-tools commit it came from (`none` on a stock image; docs/adr/0002).
LABEL org.opencontainers.image.source="https://github.com/swarm-routing/sim-containers" \
      org.opencontainers.image.url="https://github.com/swarm-routing/sim-containers" \
      org.opencontainers.image.documentation="https://github.com/swarm-routing/sim-containers#which-image" \
      org.opencontainers.image.vendor="swarm-routing" \
      org.opencontainers.image.authors="swarm-routing (https://github.com/swarm-routing)" \
      org.opencontainers.image.created="${CREATED}" \
      org.opencontainers.image.ref.name="${REF_NAME}" \
      org.opencontainers.image.base.name="${BASE_NAME}" \
      org.opencontainers.image.base.digest="${BASE_DIGEST}" \
      org.opencontainers.image.revision="${REVISION}" \
      io.github.swarm-routing.build-run="${BUILD_RUN}" \
      org.opencontainers.image.version="${NS3_VERSION}" \
      io.github.swarm-routing.ns3.profile="${BUILD_PROFILE}" \
      io.github.swarm-routing.ns3.base="${BASE_OS}" \
      io.github.swarm-routing.ns3.patches="${NS3_PATCHES:-none}" \
      io.github.swarm-routing.sim-tools.commit="${SIM_TOOLS_COMMIT:-none}" \
      org.opencontainers.image.title="ns3-dev ${NS3_VERSION} ${BUILD_PROFILE}${NS3_PATCHES:+-patched} (${BASE_OS})" \
      org.opencontainers.image.description="ns-3 ${NS3_VERSION} ${BUILD_PROFILE} profile on ${BASE_OS}${NS3_PATCHES:+, patched (${NS3_PATCHES})}: a warm Ninja build for swarm-routing contrib modules" \
      org.opencontainers.image.licenses="GPL-2.0-only"

WORKDIR /opt/ns-3
CMD ["bash"]
