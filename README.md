# sim-containers

<!-- org-sync:begin badges -->
| Group | Badges |
| --- | --- |
| Build | [![CI](https://github.com/swarm-routing/sim-containers/actions/workflows/publish-images.yml/badge.svg)](https://github.com/swarm-routing/sim-containers/actions/workflows/publish-images.yml) [![Container Security (Hadolint & Trivy)](https://github.com/swarm-routing/sim-containers/actions/workflows/container-security.yml/badge.svg)](https://github.com/swarm-routing/sim-containers/actions/workflows/container-security.yml) [![Hadolint](https://img.shields.io/github/check-runs/swarm-routing/sim-containers/main?nameFilter=hadolint&label=Hadolint&logo=docker)](https://github.com/swarm-routing/sim-containers/actions/workflows/container-security.yml) [![Trivy](https://img.shields.io/github/check-runs/swarm-routing/sim-containers/main?nameFilter=trivy-config&label=Trivy&logo=aquasecurity)](https://github.com/swarm-routing/sim-containers/security/code-scanning) [![GHCR: ns3-dev](https://img.shields.io/badge/ghcr.io-swarm--routing%2Fns3--dev-blue?logo=docker)](https://github.com/orgs/swarm-routing/packages/container/package/ns3-dev) |
| Quality | [![Quality Gate Status](https://sonarcloud.io/api/project_badges/measure?project=swarm-routing_sim-containers&metric=alert_status)](https://sonarcloud.io/summary/new_code?id=swarm-routing_sim-containers) [![Security Rating](https://sonarcloud.io/api/project_badges/measure?project=swarm-routing_sim-containers&metric=security_rating)](https://sonarcloud.io/summary/new_code?id=swarm-routing_sim-containers) [![CodeRabbit Pull Request Reviews](https://img.shields.io/coderabbit/prs/github/swarm-routing/sim-containers?utm_source=oss&utm_medium=github&utm_campaign=swarm-routing%2Fsim-containers&labelColor=171717&color=FF570A&link=https%3A%2F%2Fcoderabbit.ai&label=CodeRabbit+Reviews)](https://coderabbit.ai) |
| Release | [![Release](https://img.shields.io/github/v/release/swarm-routing/sim-containers?sort=semver&cacheSeconds=1800)](https://github.com/swarm-routing/sim-containers/releases) [![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24202109.svg)](https://doi.org/10.5281/zenodo.24202109) [![Cite](https://img.shields.io/badge/cite-CITATION.cff-blue)](CITATION.cff) [![Licence: MIT OR GPL-2.0-only tooling](https://img.shields.io/badge/licence-MIT%20OR%20GPL--2.0--only%20tooling-blue)](LICENSING.md) |
| Trust | [![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/swarm-routing/sim-containers/badge)](https://scorecard.dev/viewer/?uri=github.com/swarm-routing/sim-containers) [![OpenSSF Best Practices](https://www.bestpractices.dev/projects/16818/badge)](https://www.bestpractices.dev/projects/16818) [![Images signed: cosign](https://img.shields.io/badge/images%20signed-cosign-success)](SECURITY.md#verifying-what-it-ships) |
| Community & docs | [![Colony Arena: sim-containers](https://img.shields.io/badge/Colony%20Arena-project%20page-orange)](https://swarm-routing.github.io/projects/sim-containers/) [![Open RCAPA](https://img.shields.io/github/issues/swarm-routing/sim-containers/rcapa?label=open%20RCAPA&color=blue)](https://github.com/swarm-routing/sim-containers/blob/main/docs/rcapa/README.md) [![Conventional Commits](https://img.shields.io/badge/Conventional%20Commits-1.0.0-yellow)](https://www.conventionalcommits.org) |
<!-- org-sync:end badges -->

Pre-built **ns-3** images for `swarm-routing` contrib modules:
`ghcr.io/swarm-routing/ns3-dev` (public, no login needed). The ns-3 tree at
`/opt/ns-3` is already configured and built (Ninja), so a downstream module
compiles alone instead of rebuilding ns-3.

## Which image

**Only the release ns-3 supports is maintained.** ns-3 maintains its latest
release only (no maintenance branches, no backports; fixes arrive as a new
release or, rarely, a point release such as 3.46.1). So the automatic
pipelines build **the latest ns-3 release** only, read from upstream's tags by
[`tools/ns3_matrix.py`](tools/ns3_matrix.py): a new release is picked up
within a week, and every image change or OS security refresh (#27) rebuilds
it alone. Follow it with the `latest-*` tags. An OS security refresh is the
*Publish images* workflow dispatched with `refresh: true`: it rebuilds the
supported release only, with its OS-package layer rerun (`REFRESH=<run id>`)
so the distribution's fixes since the base digest are installed, then tests
and promotes it like any build (the rolling tags move; the `-<sha7>` pins stay,
and the refreshed image gets its own `-<sha7>-r<run>` pin).
It starts by itself: the daily *OS refresh* workflow (`os-refresh.yml`, #218)
scans the `latest-*` images with Trivy and dispatches the refresh when an OS
package has a fixable vulnerability of MEDIUM or higher, at most once a day; a
failed refresh opens an issue here. The CVEs a refresh cannot fix (no fixed
version yet, or not in an OS package) and the LOW ones are listed in one issue, *[security] unfixed CVEs
in ns3-dev images*, which every scan rewrites (#30).

| Release | Base | Profiles |
|---|---|---|
| the supported release (3.49 today) | Ubuntu 24.04 | `default`, `debug`, `sanitized`, `optimized` |
| the supported release | Debian 13, Debian 13 slim | `default`, `debug` |
| the supported release | Alpine 3.24 — **experimental**, may be missing | `debug` |
| the supported release, **patched** ([below](#the-patched-variant)) | Ubuntu 24.04 | `debug`, `sanitized` |
| any older release, **on demand** | Ubuntu 24.04 | `default`, `debug` |

**Older releases are history.** 3.40–3.48 were published once, on 2026-11-01,
and their tags keep working, but no automatic pipeline rebuilds them (no new
base image, no OS security fix). A maintainer builds any ns-3 release on demand
with the *Publish images* workflow's `versions` input (e.g. `3.36,3.42`); to
ask for one, [open an image request](#need-another-distribution-version-or-compiler).
Releases older than 3.40 have not been smoke-tested on these bases: an
on-demand build reports whether the smoke test passes.

| Profile | ns-3 configure | What it is for |
|---|---|---|
| `default` | `-d default`: `-Os -g`, asserts + `NS_LOG` on | general use; what a tree configured without `-d` gets |
| `debug` | `-d debug`: `-O0 -g`, asserts + `NS_LOG` on | CI default — asserts catch real bugs |
| `sanitized` | `-d debug --enable-sanitizers` (ASan + LSan + UBSan) | CI memory-safety leg: out-of-bounds, use-after-free, leaks, UB |
| `optimized` | `-d release`: `-O3`, asserts and logs compiled out | benchmark campaigns only, never CI |

`optimized` maps to ns-3's **`release`** profile, not ns-3's `optimized`: the
latter adds `-march=native`, which makes an image built on one runner crash
with SIGILL on another CPU.

| Tag | Image |
|---|---|
| `:latest`, `:latest-debug`, `:latest-sanitized`, `:latest-slim`, … | the supported release; moves to the next ns-3 release when it ships |
| `:3.49`, `:3.49-debug` (`-default`, `-sanitized`, `-optimized`) | Ubuntu, that release and profile |
| `:3.49-debian-debug`, `:3.49-slim` (`= -slim-default`) | other bases |
| `:3.46-debug` and `:3.46.1-debug` | a patch release is tagged under both numbers |
| `:latest-debug-patched`, `:latest-sanitized-patched`, `:3.49-debug-patched`, `:3.49-sanitized-patched` | the [patched variant](#the-patched-variant): Ubuntu, sim-tools' self-detecting ns-3 patches applied |
| any versioned tag + `-<sha7>` | immutable: the sim-containers commit that built it |
| any versioned tag + `-<sha7>-r<run id>-<attempt>` | immutable: a later build of a commit whose `-<sha7>` tag already names another image (an OS security refresh, a dispatch, a re-run); the suffix is its `io.github.swarm-routing.build-run` label |

CI that should track ns-3 uses `latest-debug` / `latest-sanitized`; anything
that produces a published number pins a versioned immutable tag: `-<sha7>`, or
`-<sha7>-r<run id>-<attempt>` for a refreshed image. Every digest published
since #356 has one (`tools/promote_tags.py pinned` prints it), and neither form
ever moves. An `ns3-dev` or `ns3-protocol-dev` digest rebuilt from an already
published commit before that may have rolling tags only; it gets none
afterwards, so pin the next published one instead.

### The patched variant

Beside the stock images, which stay stock and available for comparison, the
supported release's Ubuntu `debug` and `sanitized` images also come
**patched**: the same build, with the self-detecting ns-3 patches of
[swarm-routing/sim-tools](https://github.com/swarm-routing/sim-tools)
`ns3/patches/` applied to the source before configure
([ADR-0002](docs/adr/0002-patched-image-variant.md); sim-tools ADR-0002,
[swarm-routing/sim-tools#381](https://github.com/swarm-routing/sim-tools/issues/381)).
Each patch's `apply.sh` decides from the source (applies where the bug is,
skips where it is fixed or already patched, fails the build where the bug is
there but the patch does not fit), so the variant never carries a patch for
a bug its tree does not have.

| Patch | Bug | Since |
|---|---|---|
| NS3-005 | AODV route lifetime overflow: a route that never expires plus `Now()` overflows `int64` when an interface comes up after t=0 (UBSan aborts the run) ([swarm-routing/sim-tools#374](https://github.com/swarm-routing/sim-tools/issues/374)) | sim-tools `1b36c739` |

What it carries, readable without running it:

- labels `io.github.swarm-routing.ns3.patches` (the patch set, e.g. `NS3-005`;
  `none` on a stock image) and `io.github.swarm-routing.sim-tools.commit`
  (the full sim-tools commit the patches came from, pinned in
  `tools/ns3_matrix.py`; `none` on a stock image); the title and description
  say `patched`;
- `/opt/ns-3/.swarm-patches`: the patch set, the sim-tools repository and
  commit, which patches applied and which skipped, and each `apply.sh` line;
- `/usr/local/share/ns3-patches/<ID>/`: each patch as fetched (the patch,
  `apply.sh`, the reproducer).

The `patches` test stage proves it on every build (the reproducer runs clean
under the sanitizers, and `apply.sh` finds the tree already patched) and
proves that every stock image carries no patch. Use the patched variant
where a patched bug would stop a run (e.g. a sanitized AODV campaign hitting
NS3-005); use the stock tags to compare against upstream ns-3. Pin an
immutable tag (`-patched-<sha7>`, with its `-r…` suffix if it has one) in anything that produces a published number.

CI tools: the `debug` and `sanitized` images carry `gcovr` (pinned, see
`--coverage` below); `debug` also carries `unzip`, `curl` and `gnupg`, which
the org's `reusable-ns3-ci.yml` SonarQube step uses to fetch and verify the
scanner (#88). Both steps install them by apt only when they are missing.

Toolchains: Ubuntu 24.04 gcc-13 / CMake 3.28; Debian 13 gcc-14 / CMake 3.31;
each tree builds in its own C++ standard (ns-3's `CMAKE_CXX_STANDARD_MINIMUM`:
C++17 for 3.40, C++20 for 3.41–3.45, C++23 from 3.46; the structure test reads
it from the tree and checks the build used it). *Slim* only means the smaller `debian:13-slim`
base: the image is mostly the built ns-3 tree, which cannot be trimmed without
losing the warm incremental build. Alpine (musl) is outside ns-3's supported
platforms and can never have a `sanitized` image (no ASan/LSan on musl).

Modules built: `core network internet wifi mesh mobility energy flow-monitor
applications point-to-point csma aodv olsr dsdv dsr stats` (plus their
dependencies).

### The protocol-CI image (`ns3-protocol-dev`)

`ghcr.io/swarm-routing/ns3-protocol-dev` is an ns3-dev image with the two
modules every swarm-routing protocol builds on already built in its warm
tree: **swarm-core** (swarm-routing/swarm-adapter-ns3) and **routing-bench**
(swarm-routing/sim-tools `ns3/routing-bench`), each at its newest release
tag. A protocol's CI on it compiles only the protocol module. Profiles
`debug` and `sanitized` (what CI consumes), Ubuntu.

| Tag | Image |
|---|---|
| `:latest-debug`, `:latest-sanitized` | the supported ns-3 release with the newest module releases |
| `:3.49-debug` | that ns-3 release with the newest module releases |
| `:3.49-debug-adapter2.2.0-swarmcore2.1.0-routingbench1.1.3` | those exact versions: swarm-adapter-ns3 2.2.0, the swarm-core release its `swarm-core.lock` names (2.1.0), routing-bench 1.1.3 (rebuilt when ns3-dev's image moves) |
| the tag above + `-<sha7>` | immutable: the sim-containers commit that built it; a later build of the same commit gets `-<sha7>-r<run id>-<attempt>`, as on ns3-dev |
| `:3.49-debug-swarmcore2.2.0-routingbench1.1.3` | the former name of the same image (the adapter's version under `swarmcore`), still moved with it |

Use the image's paths for the prebuilt modules, listed first, and your own
module after them; `--quality-modules` keeps the quality options off the
prebuilt ones:

```bash
docker run --rm -v "$PWD:/src/ara:ro" ghcr.io/swarm-routing/ns3-protocol-dev:latest-debug bash -c \
    '. /opt/ns-3/.swarm-modules.env && ns3-build-contrib --strict-warnings --quality-modules ara \
         --test $SWARM_MODULE_SPECS ara=/src/ara/ns3'
```

`/opt/ns-3/.swarm-modules.env` records each module (`SWARM_PREBUILT`: its
repository, tag, commit and path) and the swarm-core release the module
swarm-core builds on (`SWARM_CORE_LOCK`: `owner/repo@tag commit`, read from
swarm-adapter-ns3's `swarm-core.lock` at that release), and the image labels
carry the same (`io.github.swarm-routing.dependencies`,
`.swarm-adapter-ns3.version`, `.swarm-core.version` and `.swarm-core.commit`:
the locked swarm-core release, `.routing-bench.version`, `.ns3-dev.image`: the
ns3-dev digest it was built on). Its `org.opencontainers.image.version` is its
own tag (`3.49-debug-adapter…`), not the ns-3 release, which is `NS3_VERSION`
in the image. The org's `reusable-ns3-ci.yml` uses it with `protocol-image: true`: a
`dependencies` entry at the commit the image holds is used prebuilt, any other
is built from source over it, as before. Measured on ns-3.49 with ARA
(swarm-core v2.0.0, routing-bench v1.1.3, `--strict-warnings`, 4 cores): 67
Ninja steps on ns3-dev, 33 on ns3-protocol-dev (ARA's own 18, the
routing-bench programs rebuilt with ARA's arm registered, the executables
that link every module); the build took 50 s against 20 s on `debug`, 115 s
against 44 s on `sanitized`.

*Publish protocol images* (`publish-protocol-images.yml`) builds it from
`docker/protocol/Dockerfile` with the inputs `tools/protocol_images.py`
resolves (ns3-dev `latest-*` by digest, each module's highest `vX.Y.Z` tag
and its commit), after every successful *Publish images* run on main and
daily, and only when an input changed; it is tested by digest
(`test/run.sh`, every stage but `unit`, `labels` and `protocol` included) before it is
tagged. It inherits ns3-dev's `unit` verdict: its stock ns-3 libraries are
the base ns3-dev image's files, unrebuilt, which its `protocol` stage proves
(golden rule 17's one exception; maintainer decision 2026-11-24, #256). The
package name and the tag scheme above are kept as built (maintainer decision
2026-11-24, #256).

## Need another distribution, version or compiler?

The published set is deliberately small: the release ns-3 supports (older
releases on demand), on **Ubuntu, Debian (and debian-slim) and Alpine**, built
with each distribution's own gcc. There are **no Windows or macOS images**: on those
hosts run these Linux images through Docker Desktop, Colima or WSL2.

If your work needs something else (another distribution or release, such as
Rocky Linux or Ubuntu 22.04; a specific compiler, such as clang or an older
gcc; an older ns-3 release that should be built or maintained; extra ns-3 modules or features such
as MPI or Python bindings), **[open an *Image request* issue](https://github.com/swarm-routing/sim-containers/issues/new?template=image-request.yml)**
with your ns-3 requirements: version, distribution, compiler, profile,
architecture, the modules you need, and why an existing image does not fit.
Requests that name a concrete lab, cluster or CI constraint are what get an
image added.

## Building a contrib module

```bash
docker run --rm -v "$PWD:/src/ara:ro" ghcr.io/swarm-routing/ns3-dev:3.49-debug \
    ns3-build-contrib --test /src/ara
```

`ns3-build-contrib [--test] [--suite S]... [--modules "a;b"] [--run "PROG ARGS"]... [--strict-warnings] [--coverage] <dir|name=dir>...`
symlinks each directory into `/opt/ns-3/contrib/<name>`, reconfigures with the
image's own flags (stored in `/opt/ns-3/.swarm-configure.env`), builds, then
runs the test suites and programs. Dependencies go first:

```bash
ns3-build-contrib swarm-core=/src/swarm-adapter-ns3 ara=/src/ARA/ns3 --test
```

Two quality options touch the named modules only, never ns-3, so the build
stays incremental:

- `--strict-warnings` compiles them with `-Wall -Wextra -Wpedantic -Wshadow
  -Wnon-virtual-dtor -Wold-style-cast -Wcast-align -Woverloaded-virtual
  -Wnull-dereference -Wformat=2 -Werror`; ns-3's headers are `-isystem` for
  them, so only the module's own code is judged (its own headers too, also
  when included as `ns3/<header>.h`). A call to a `[[deprecated]]` API stays
  a warning (`-Wno-error=deprecated-declarations`), so a dependency that
  deprecates before it removes (swarm-core's two-step policy) does not break
  the module's build (#167).
- `--coverage` compiles and links them with `--coverage` (gcov); after
  `--test`, the `.gcda` files are under `/opt/ns-3/cmake-cache/contrib/<name>/`.
  The `debug` and `sanitized` images carry `gcovr` (pinned with hashes in
  [`docker/gcovr-requirements.txt`](docker/gcovr-requirements.txt), in its own
  venv at `/opt/gcovr`); the `.gcda` files go with the container, so report in
  the same run:

  ```bash
  docker run --rm -v "$PWD:/src/ara:ro" ghcr.io/swarm-routing/ns3-dev:latest-debug bash -c '
      ns3-build-contrib --coverage --test ara=/src/ara/ns3 &&
      cd /opt/ns-3/cmake-cache && gcovr --root /src/ara/ns3 --filter /src/ara/ns3/ .'
  ```

- `--quality-modules "a;b"` limits both to those modules (default: every
  module given), so a dependency built alongside is not judged:
  `ns3-build-contrib --strict-warnings --quality-modules ara swarm-core=/src/swarm-adapter-ns3 ara=/src/ara/ns3`.

The org's `reusable-ns3-ci.yml` turns them on with its `strict-warnings` and
`coverage` inputs.

For your project's CI (GitHub Actions, GitLab, plain `docker run`), see
[docs/guides/ci-cd.md](docs/guides/ci-cd.md).

The name must match the module's `build_lib(LIBNAME …)`; `core` and stock
module names are refused. CI repos use
[`reusable-ns3-ci.yml`](https://github.com/swarm-routing/.github/blob/main/.github/workflows/reusable-ns3-ci.yml)
instead of calling this by hand.

## Building the images

```bash
python3 tools/ns3_matrix.py | python3 -m json.tool | less   # what CI will build
docker build -f docker/Dockerfile --build-arg NS3_VERSION=3.48 \
    --build-arg BUILD_PROFILE=debug -t ns3-dev:3.48-debug .  # BASE_IMAGE/BASE_OS for other bases
test/run.sh ns3-dev:3.48-debug                             # every test stage, as CI runs them
test/run.sh --stages structure,smoke ns3-dev:3.48-debug   # some of them (see "Split test jobs")
```

`test/run.sh <image>` runs every test stage against one image: `labels` on
the host from the image config, every other stage in a fresh container with
this repository mounted read-only (pass `EXPECT_VERSION`, `EXPECT_PROFILE`,
`EXPECT_OS`, `EXPECT_VARIANT`, `EXPECT_PATCHES`, `EXPECT_SIM_TOOLS_COMMIT`,
`EXPECT_REVISION` to compare against what the image should be; CI passes its
matrix entry and commit):

| Stage | Checks |
|---|---|
| `labels` | all 14 `org.opencontainers.image.*` keys the OCI image spec pre-defines are set (#269, #270), with the right values: source, url, documentation, vendor, authors, licence, created (the commit's time), ref.name (the image's own versioned tag), base name and digest, ns-3 version, profile, base, title and description (both naming the ns-3 version, profile and base, e.g. `ns3-dev 3.49 debug (ubuntu)`, and `patched` on the [patched variant](#the-patched-variant)), the patch set and sim-tools commit (`none` on a stock image), revision, build run; for a candidate addressed by digest, the index annotations too (the same 14 keys, equal to the labels), which the registry's package page shows and promote copies unchanged |
| `structure` | `/opt/ns-3` configured and built, `ns3-build-contrib` on `PATH`, the environment, the recorded configure line and module list (equal to the Dockerfile's, every module built), the CMake cache matching the profile (build type, asserts, logs, sanitizers, no native optimizations, examples and tests on), the C++ standard the tree requires, `gcovr` at its pinned version on `debug` and `sanitized`, `unzip`, `curl` and `gpg` on `debug` |
| `profile` | the profile does what its name says: asserts abort and `NS_LOG` prints (`default`, `debug`, `sanitized`) or both are compiled out (`optimized`); on `sanitized`, a planted use-after-free, leak and signed overflow are each reported by ASan, LSan and UBSan; no AVX/AVX-512 instruction in the stock core library (nothing built for the build machine's CPU) |
| `smoke` | builds `test/fixtures/swarm-hello`, runs its test.py suite, fails above 40 Ninja steps (the warm cache was missed); `--strict-warnings`, `--quality-modules` and `--coverage` do what they promise, and the image's `gcovr` reports the module's coverage |

| `integration` | ns-3 actually simulates: the tutorial `first`; the routing modules' own examples `aodv-example` (must deliver), `dsdv-manet` and `olsr-hna` (must deliver); and [`manet-canary`](test/fixtures/manet-canary/) (16 nodes, random waypoint) with AODV, OLSR and DSDV, dense (must deliver) and sparse (partitioned), each under a wall-clock budget: a run that does not finish is a hang |

| `patches` | a stock image carries no patch (no `/opt/ns-3/.swarm-patches`, no `/usr/local/share/ns3-patches`; whether its AODV has NS3-005's code is reported, not gated, so an upstream fix still promotes); a [patched](#the-patched-variant) image's record names its patch set and sim-tools commit (equal to `EXPECT_PATCHES`, `EXPECT_SIM_TOOLS_COMMIT`), each patch's `apply.sh --dry-run` finds the built tree already patched (or still skips one it skipped), and each applied patch's reproducer runs clean where it can tell (NS3-005's on `sanitized`, SKIP elsewhere); `EXPECT_VARIANT=stock\|patched` says which the image must be |

| `unit` | ns-3's own QUICK unit suites (`test.py -c unit -f QUICK`) for the modules in [`test/ns3-suites.txt`](test/ns3-suites.txt): the MANET stack (core, network, internet, mobility, wifi, propagation, aodv, olsr, dsdv, mesh, the `full` group) on `debug` and `sanitized`, core/network/internet (`light`) on `default` and `optimized`; `UNIT_SET=full\|light` overrides the profile's group. Their test libraries are built in the throwaway container. Every suite's time is in the job log, the 15 slowest in the step summary |

Unit-stage cost per image (ns-3.49, GitHub-hosted runner, measured in #51's run):

| Image | Group | Suites | Test-library build | test.py |
|---|---|---|---|---|
| `3.49-debug` | full | 213 | 365 s | 486 s |
| `3.49-sanitized` | full | 213 | 646 s | 2631 s |
| `3.49-debian-debug` | full | 213 | 497 s | 636 s |
| `3.49-slim-debug` | full | 213 | 504 s | 619 s |
| `3.49-alpine-debug` | full | 213 | 749 s | 811 s |
| `3.49` (default) | light | 134 | 167 s | 51 s |
| `3.49-optimized` | light | 134 | 203 s | 32 s |
| `3.49-debian` | light | 134 | 257 s | 90 s |
| `3.49-slim` | light | 134 | 251 s | 90 s |

The sanitized image's unit stage (~55 min) sets the length of a pipeline run.

**Split test jobs (#86).** A profile with a `split <profile> <N>` line in
[`test/ns3-suites.txt`](test/ns3-suites.txt) is tested by parallel jobs of
the same run, all on the same candidate digest. One job runs every stage but
`unit` (`test/run.sh --stages labels,...,integration`). The unit stage runs
as one job (N = 1) or as N shards (`--stages unit --unit-shard i/N`), each
listed as `shard <group> i/N <module>...`. The shards must list every module
of the group exactly once: `tools/ns3_matrix.py --check-suites` fails the
pipeline's first job otherwise, and `test/unit.sh` refuses such a shard at
run time. Each job leaves its own pass marker, and promote tags the digest
only when every job of the image passed (`tools/pass_markers.py`).
`test/run.sh` with no option still runs everything, as local runs, fork PRs
and on-demand builds do.

Today only `sanitized` is split, as `split sanitized 1`: the stages but unit
(712 s in #89's run) run beside the unit stage (2475 s). The unit stage stays
one job because its wall time is one suite. `ns3-tcp-cubic` (internet) takes
1936 s under ASan+UBSan, and the other 212 suites (5022 s of suite time) fit
on the remaining three cores beside it. No shard split can finish below that
suite, and an internet-only shard would save about 6 more minutes for about
23 more runner-minutes.

**Pull requests run a smaller unit set (#87).** On a pull request the
Debian, slim and Alpine images run the `light` group: they differ from
Ubuntu's only in the base OS, and the `full` group on all three cost about
40 runner-minutes per PR run. Ubuntu `debug` and `sanitized` still run
`full` on every PR. A PR never tags anything: every push to `main` runs every
stage on every image, each with its profile's group (`full` on every debug
and sanitized image), before the digest is promoted. The workflow sets
`UNIT_SET` from the event and the matrix entry (`pr_unit_set` in
`tools/ns3_matrix.py`); `test/run.sh` without it runs the profile's group,
as a local run, a schedule or a dispatch does.
The step summary says which set ran and why.

**Some suites run on `main` only (#86, maintainer decision (c)).** On a pull
request (`UNIT_PR=1`, set by the workflow) every image's unit stage leaves
out the suites on the `main-only` line of
[`test/ns3-suites.txt`](test/ns3-suites.txt), whatever its group. Today that
is `ns3-tcp-cubic` (internet, so in both groups): one upstream suite that
took 1343–1936 s under ASan+UBSan, 470 s on `debug` and 348 of the 350 s of
`test.py` on the light Debian images, and so set both the sanitized job's
wall time and most of a PR run's runner minutes. The job log and the step
summary name each deferred suite (a SKIP note). Pushes to `main`, schedule
and dispatch runs, and any run without `UNIT_PR`, run it; promotion happens
only on `main`, so every published image is still tested with it.

**Pull requests test only the images they affect (#86, #87).** Every image
is still built (mostly cache hits), then the `select` job
([`tools/pr_tests.py`](tools/pr_tests.py)) compares each candidate with the
image its versioned tag (e.g. `3.49-debug`) points to, the one `main` last
tested and promoted. The digests always differ (each build stamps its commit,
the commit's time and its run into three labels), so it compares the content:
the layers and the config without those three labels (an image whose `created`
is not its commit's time gets every test job). Then:

| The PR's image | Test inputs* changed since `main` tested it | Tests |
|---|---|---|
| same content | none | none ("unchanged digest, already tested on main") |
| same content | some | the stages they feed (plus `labels`), on the representative images only |
| different content, or nothing to compare with | any | every test job, as before |

\* `test/` (each script and fixture feeds its own stage; `test/run.sh` and
unknown files feed every stage), `.trivyignore` (security), and the test
wiring: `tools/ns3_matrix.py`, `tools/pass_markers.py`, `tools/pr_tests.py`,
`publish-images.yml` (every stage). The diff runs from the commit the
reference was tested at (its `revision` label) to the PR's head.

The representatives are Ubuntu `debug`, `sanitized` and `optimized`, Debian
`debug`, slim `default` and Alpine `debug`: every base and every profile
once (`REPRESENTATIVES` in [`tools/ns3_matrix.py`](tools/ns3_matrix.py)).
The step summary has a line per image saying what ran and why, and
`images gate` passes when images are skipped. A fork PR makes the same choice
read-only in its build job. Pushes to `main`, schedule and dispatch runs test
every image with every stage, and only they promote: what is tagged is what
was tested.

[`test/known-failures.txt`](test/known-failures.txt) lists upstream ns-3 bugs
expected on one exact ns-3 version; each shows in the step summary as XFAIL,
and an expected failure that passes fails the stage. An entry stays while its
release can still be built on demand, so an older release's `versions` build
passes on its known bugs. Today:
**ns-3.49's stock AODV hangs in the sparse run** (#35); on 3.48 four wifi
unit suites fail with the images' module set (#49, a 3.48 test bug fixed in
3.49); on 3.41 and 3.42, 802.11b frames at 5.5 and 11 Mb/s are dropped
([nsnam/ns-3-dev#1095](https://gitlab.com/nsnam/ns-3-dev/-/work_items/1095),
fixed in 3.43), so their 11 Mb/s integration runs deliver nothing (#44).

More stages are coming (#36): fixed-seed regression.

**Downstream canary** (#44). Before `latest-*` moves, every org ns-3 module
listed in [`test/downstream.txt`](test/downstream.txt) is built and tested on
the new ubuntu `debug` candidate by `test/downstream.sh <image>`. Today's
eight lines: `swarm-adapter-ns3` (`swarm-core`), `sim-tools`
(`routing-bench` + its stock-arm delivery check, without `aodv` while #35
lasts), AntHocNet (its seven modules, swarm-core included, staged by
`make install-ns3`, its suites and `anthocnet-example`, then, through its
`ci/canary.sh`, the behaviour gates a release can move: the arm-delivery
smoke and its validation anchors, AntHocNet#1222), and ARA, BeeAdHoc, Termite, HOPNET and BeeSensor (each
protocol's `ns3/` module on `swarm-core`, its own suite). A line whose module
directory does not exist yet is skipped with the reason, so a repository can
be listed before it has an `ns3/` module. Each consumer runs in a fresh container
under a wall-clock budget, at the commit of its `main` shown in the step
summary.
The script is swarm-routing/.github's `tools/downstream/downstream.sh`
(`test/downstream.sh` is its wrapper): a library's release dry run runs the
same script on that library's consumers against its candidate
(swarm-routing/.github#482). Locally, check swarm-routing/.github out next to
this repository (or set `ORG_TOOLS_DIR`).

- **The contract for a consumer:** one line in `test/downstream.txt`
  (`name | owner/repo@ref | ns-3 range | gate | modules | suites | stage | run`), or
  a `ci/canary.sh` in the consumer's repository, which then runs instead
  (in its checkout, inside the image; exit 0 = pass). The ns-3 range
  (`3.42+`, `3.36-3.48`) decides which on-demand `versions` builds run it.
- **Gating or advisory** (the `gate` column, #215): every consumer with an
  ns-3 module is `gating`, today seven; a new protocol is `advisory` until
  its `v0.2.0` release, today BeeSensor. An advisory consumer runs the same way, but its failure
  only warns and opens (or comments on) its issue.
- **The gate:** on `main`, `latest-*` moves only if every gating consumer passes;
  a failure leaves `latest` on the previous digest and opens (or comments on)
  an issue here per consumer and release, with the log. The versioned and
  `-<sha7>` tags are not held back: the image passed its own tests.
- **Pull requests** run the canary as an advisory job (a consumer's own
  breakage must not fail an unrelated image PR); fork PRs, which push no
  candidate, skip it.

**What is tested is what is published.**
[`publish-images.yml`](.github/workflows/publish-images.yml) builds each image
**once** and pushes it to the candidate package `ghcr.io/swarm-routing/ns3-dev-ci`
(not for consumers; each clean run, PRs included, deletes its own, and a daily job sweeps leftovers and the cache's untagged versions). The tests run on that candidate
**by digest** (in one job, or in parallel jobs on that same digest for a
split profile). Only an image all of whose test jobs passed gets its `ns3-dev` tags, as a
byte-identical copy of the tested digest (no rebuild), then a keyless cosign
signature, a provenance attestation and a CycloneDX SBOM attestation (the
OS packages plus ns-3 itself; see [SECURITY.md](SECURITY.md#verifying-what-it-ships)),
all on that digest, so every tag of it carries them. The `latest-*` tags move last, and
only when every required image of the run passed. On-demand builds of older
releases go through the same tests. The buildx cache lives in
`ghcr.io/swarm-routing/ns3-dev-cache`, one tag per version × base × profile.

## Known issues and findings

Found by the image test pipeline (#36). Each one has an issue with the full
evidence; this is the summary a user of the images needs.

| ns-3 | What | Status |
|---|---|---|
| **3.49** (the supported release, `latest`) | **Stock AODV never finishes a sparse MANET run.** ns-3.49's new `Ipv4L3Protocol::SendIcmpNoRoute` (RFC 1812 ICMP "net unreachable") feeds back into AODV's deferred route output: the ICMP error has no route either, is queued through loopback into the full request queue, whose drop raises another ICMP error, all at one simulated instant (1,284,336 errors at +8.146253127 s in one run). Simulated time stops; the process spins until killed. OLSR and DSDV are unaffected; AODV-derived protocols (AntHocNet's vendored AOMDV) hang too. Reproducer, stock models only: [`manet-canary`](test/fixtures/manet-canary/) `--protocol=aodv --range=100`, which finishes in 2 s on 3.48 and never on 3.49; stock `manet-routing-compare` with its defaults does *not* trigger it. ns-3-dev `master` still has the code; reported upstream as [nsnam/ns-3-dev#1408](https://gitlab.com/nsnam/ns-3-dev/-/work_items/1408), fix proposed in [nsnam/ns-3-dev!3101](https://gitlab.com/nsnam/ns-3-dev/-/merge_requests/3101) (open, not ours). No image carries a fix for it: the stock images stay stock, and the [patched variant](#the-patched-variant) applies only sim-tools' self-detecting `ns3/patches/` (NS3-005 so far, not this one; [ADR-0002](docs/adr/0002-patched-image-variant.md)). The org works around it in the harness: sim-tools' `routing-bench` (v1.1.3+) installs AODV behind its `IcmpErrorGuardHelper`, which applies !3101's suppression rules ([swarm-routing/sim-tools#322](https://github.com/swarm-routing/sim-tools/pull/322)). | upstream bug, open; reproduced on every run as a strict expected failure (`test/known-failures.txt`); [#35](https://github.com/swarm-routing/sim-containers/issues/35), [AntHocNet#843](https://github.com/swarm-routing/AntHocNet/issues/843); the org's register: [NS3-001](https://github.com/swarm-routing/sim-tools/blob/main/docs/ns3-bugs.md) ([root cause](https://github.com/swarm-routing/sim-tools/blob/main/docs/ns3-rcapa/ns3-rcapa-aodv-icmp-livelock.md)) |
| **3.48** (history, on demand) | **Four wifi unit suites fail** (`wifi-txop`, `wifi-mlo`, `wifi-gcr`, `wifi-emlsr-basic-exchanges`) with the images' 16-module set, on both profiles; they **pass** on 3.48 with every ns-3 module and on 3.49 with the images' set. With the images' set the simulation transmits fewer frames than the test expects, and the test then indexes past its frame list (UBSan: member call on an invalid `WifiMacHeader` at `wifi-txop-test.cc:1427`, a SIGSEGV without sanitizers). The suites test 802.11ax/be machinery (EMLSR, MLO, groupcast, TXOP limits) that 802.11a/b ad-hoc MANET work does not use. | cause not yet classified (module dependency vs ns-3 test bug); an on-demand 3.48 build fails the `unit` stage until it is; [#49](https://github.com/swarm-routing/sim-containers/issues/49) |

Corrections that came out of the tests:

- **C++ standard per release**, read from each tree's
  `CMAKE_CXX_STANDARD_MINIMUM`: C++17 for 3.40, C++20 for 3.41–3.45, C++23 from
  3.46 (this README used to say C++20 up to 3.48).
- **Release-profile binaries have no profile suffix** (`ns3.49-first`, not
  `ns3.49-first-optimized`): scripts that glob `ns3*-<name>-*` find nothing on
  `optimized` images; use `ns3*-<name>*`.
- **Alpine's `timeout` is BusyBox's**: a timed-out command exits 143 (SIGTERM),
  not GNU's 124.
- **`./ns3 configure` keeps cached options**: reconfiguring without
  `--enable-modules` or `--filter-module-examples-and-tests` keeps the previous
  values from `cmake-cache/`; pass them explicitly (as `ns3-build-contrib` and
  the test stages do), or delete `cmake-cache/` for a fresh configure.

<!-- org-sync:begin citing -->
## Releases & citing

Versions follow [SemVer](https://semver.org) ([CHANGELOG.md](CHANGELOG.md)). Each release is listed under [Releases](https://github.com/swarm-routing/sim-containers/releases), built by the org's release workflow and archived on [Zenodo](https://zenodo.org) with its own DOI.

To cite this repository, use the “Cite this repository” button (from [CITATION.cff](CITATION.cff)):

| DOI | resolves to |
|---|---|
| [`10.5281/zenodo.24202109`](https://doi.org/10.5281/zenodo.24202109) | **concept DOI**: always the latest release. This is the badge above, and the right citation when you mean this project. |

Each release also has its own **version DOI**, listed on [its Zenodo record](https://doi.org/10.5281/zenodo.24202109): cite that one when you reproduce a number measured at that release.

Please also cite the work it builds on:

- G. F. Riley, T. R. Henderson, *The ns-3 Network Simulator*, Modeling and Tools for Network Simulation, pp. 15–34, 2010, [doi:10.1007/978-3-642-12331-3_2](https://doi.org/10.1007/978-3-642-12331-3_2). The simulator every image builds, configured and pre-built at /opt/ns-3.

Using it in your work? Contributions are welcome, and citing the DOI helps just as much.
<!-- org-sync:end citing -->

<!-- org-sync:begin develop -->
## Develop

New here? [docs/development.md](docs/development.md) is the developer guide:
the tools to install, how to get the code and its dependencies, how to
build, test, run and lint it, the Docker images, what CI checks and how to
read a red run. How changes are proposed, reviewed and released is the org's
[CONTRIBUTING.md](https://github.com/swarm-routing/.github/blob/main/CONTRIBUTING.md).
Where this repository sits among the org's layers and hosts:
[the org's architecture](https://github.com/swarm-routing/.github/blob/main/docs/architecture.md).
Whether a regression here gets an RCAPA (root cause analysis with corrective
and preventive actions), and how: [docs/rcapa/README.md](docs/rcapa/README.md).
<!-- org-sync:end develop -->

## Epics

<!-- epics:begin -->
<!-- Generated by swarm-routing/.github tools/epics/epics.py from the issues labelled `epic`; edit the issues, then re-run it. -->

What is planned and in progress here: the issues labelled [`epic`](https://github.com/swarm-routing/sim-containers/issues?q=label%3Aepic). An epic's open sub-issues carry a `priority:*` and a `model:*` label, so a contributor or an AI agent can pick one up ([how issues work](https://github.com/swarm-routing/.github/blob/main/CONTRIBUTING.md#issues)). The whole org's plan: the [roadmap](https://github.com/swarm-routing/.github/blob/main/ROADMAP.md#epics).

| Epic | Status | Sub-issues closed |
|------|--------|-------------------|
| [#12](https://github.com/swarm-routing/sim-containers/issues/12) developer documentation for the ns3-dev images (usage, per-image pages, debugging, CI/CD) kept current by AI review | In progress | 1 / 7 |
| [#19](https://github.com/swarm-routing/sim-containers/issues/19) OS and compiler coverage — the platforms ns-3 supports and researchers use | In progress | 2 / 6 |
| [#27](https://github.com/swarm-routing/sim-containers/issues/27) security refresh — keep the supported ns-3 release's images patched (scheduled base refresh + scan-triggered rebuilds; older releases on demand) | In progress | 2 / 5 |
| [#36](https://github.com/swarm-routing/sim-containers/issues/36) image test pipeline — every image built is tested by digest (security, structure, unit, profile, integration, regression, downstream) before any tag moves | In progress | 5 / 9 |
| [#172](https://github.com/swarm-routing/sim-containers/issues/172) developer experience: a newcomer can build, test and contribute from the docs alone | In progress | 1 / 1 |
| [#210](https://github.com/swarm-routing/sim-containers/issues/210) Post-rename stabilization, path-filtered layout (ns3/ + emane/), and canary trim | In progress | 1 / 3 |
| [#11](https://github.com/swarm-routing/sim-containers/issues/11) multi-platform ns3-dev images (linux/amd64 + linux/arm64) with docker buildx | Planned | 0 / 1 |

<details><summary>Closed: 1 epic</summary>

| Epic | Closed |
|------|--------|
| [#3](https://github.com/swarm-routing/sim-containers/issues/3) ns3-dev image matrix — top 10 ns-3 versions, full profiles on the latest 3, Ubuntu/Debian/slim bases | Done 2026-11-02 |

</details>

<!-- epics:end -->

## Licence

Per directory, as AntHocNet ([LICENSING.md](LICENSING.md)): the image tooling
(`docker/`, the `test/*.sh` stage scripts, `tools/`, the workflows) is `MIT OR GPL-2.0-only`; the ns-3
fixture module and everything else is `GPL-2.0-only`. The published images
contain ns-3 and are distributed under GPL-2.0.
