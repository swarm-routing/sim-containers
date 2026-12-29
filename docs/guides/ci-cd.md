# ns-3 CI with the ns3-dev images

The `ghcr.io/swarm-routing/ns3-dev` images hold ns-3 already configured and
built, so a CI job compiles only your contrib module. They are public: no
login and no token. This page is for any ns-3 project; its GitHub Actions jobs
and its `docker run` command run in this repository's CI
([`docs-examples.yml`](../../.github/workflows/docs-examples.yml)) on its small
test module, `swarm-hello`.

In every example, replace `swarm-hello=test/fixtures/swarm-hello` with
`<name>=<directory>`: the name in your module's `build_lib(LIBNAME …)` and the
directory that holds its `CMakeLists.txt`. When that is the repository's root,
the directory is `.` in the GitHub and GitLab jobs, which start in the
checkout, and `/src` in the `docker run` command. `ns3-build-contrib` builds it and, with `--test`, runs the test suite of
the same name; its other options are in the README's
[Building a contrib module](../../README.md#building-a-contrib-module).

## GitHub Actions: one job

```yaml
name: CI
on: [push, pull_request]
permissions:
  contents: read
jobs:
  module:
    runs-on: ubuntu-latest
    timeout-minutes: 20
    container: ghcr.io/swarm-routing/ns3-dev:latest-debug
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - run: ns3-build-contrib --test swarm-hello=test/fixtures/swarm-hello
```

`debug` is the profile to start with: ns-3's asserts and logs are on. `latest`
is the release ns-3 supports; [Which tag to use](#which-tag-to-use) has the
others.

## GitHub Actions: several releases and the sanitizers

```yaml
name: CI
on: [push, pull_request]
permissions:
  contents: read
jobs:
  matrix:
    name: ns-${{ matrix.ns3 }} ${{ matrix.profile }}
    runs-on: ubuntu-latest
    timeout-minutes: 30
    strategy:
      fail-fast: false
      matrix:
        include:
          - { ns3: '3.40', profile: debug }      # C++17
          - { ns3: '3.42', profile: debug }      # C++20
          - { ns3: '3.49', profile: debug }      # C++23
          - { ns3: '3.49', profile: sanitized }
    container: ghcr.io/swarm-routing/ns3-dev:${{ matrix.ns3 }}-${{ matrix.profile }}
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - run: ns3-build-contrib --test swarm-hello=test/fixtures/swarm-hello
```

- `fail-fast: false` lets every leg finish, so you see whether a failure
  belongs to one release or to all of them.
- The `sanitized` leg finds out-of-bounds accesses, use-after-free, leaks and
  undefined behaviour. It is slower and its image is the largest.
- List the legs instead of crossing two lists: not every release has every
  profile. The supported release has all four; most older ones have `default`
  and `debug` only (README, [Which image](../../README.md#which-image)).

Your module is compiled with the C++ standard of the ns-3 release
(`CMAKE_CXX_STANDARD_MINIMUM` in ns-3's
[CMake macros](https://gitlab.com/nsnam/ns-3-dev/-/blob/ns-3.41/build-support/macros-and-definitions.cmake),
here of 3.41):

| ns-3 | Standard |
|---|---|
| 3.40 | C++17 |
| 3.41 to 3.45 | C++20 |
| 3.46 to 3.49 | C++23 |

So a module that supports 3.40 must compile as C++17. Guard newer features by
`__cplusplus`, and API changes by ns-3 version;
[`swarm-hello`](../../test/fixtures/swarm-hello/CMakeLists.txt) does both.

## The org's reusable workflow

Repositories of swarm-routing call one workflow instead. It adds the format,
licence-header and coverage checks:

```yaml
name: CI
on: [push, pull_request]
permissions:
  contents: read
  packages: read   # the called workflow asks for it; without it GitHub refuses the run
jobs:
  ns3:
    uses: swarm-routing/.github/.github/workflows/reusable-ns3-ci.yml@5784e9bb4dec301e227a7cf1a620132b8bc884a6 # main@2026-12-27
    with:
      modules: my-module=ns3
```

The workflow is pinned to a commit, as every action should be; take the newest
commit of that repository's `main`. `modules` is the only required input. The ones most often set:

| Input | Default | What it does |
|---|---|---|
| `dependencies` | none | modules to build first, one `name=owner/repo@ref[:subdir]` per line |
| `ns3-versions` | `["latest"]` | the releases to build on |
| `profiles` | `["debug", "sanitized"]` | the image profiles |
| `test-suites` | one per module | the `test.py` suites |
| `run` | none | programs to run as smoke tests, one per line |
| `strict-warnings` | `false` | your module's warnings are errors |
| `coverage` | `false` | reports line and branch coverage |
| `format` | `true` | checks the format with clang-format 18 |

The [workflow file](https://github.com/swarm-routing/.github/blob/main/.github/workflows/reusable-ns3-ci.yml)
documents every input. Its licence-header check expects the org's headers, so
an outside project is better served by the two jobs above.

## GitLab CI

```yaml
module:
  image: ghcr.io/swarm-routing/ns3-dev:$NS3-$PROFILE
  timeout: 30 minutes
  parallel:
    matrix:
      - NS3: ['3.42', '3.49']
        PROFILE: debug
      - NS3: '3.49'
        PROFILE: sanitized
  script:
    - ns3-build-contrib --test swarm-hello=test/fixtures/swarm-hello
```

## Any other CI: `docker run`

Run it from the repository's root:

```sh
set -eu
docker run --rm -v "$PWD:/src:ro" ghcr.io/swarm-routing/ns3-dev:latest-debug \
    ns3-build-contrib --test swarm-hello=/src/test/fixtures/swarm-hello
```

The checkout is at `/src`, so a module in a subdirectory is `/src/<directory>`.
It is mounted read-only: everything the build writes stays in the
container and goes with it. The exit status is the build's or the tests'.

## Which tag to use

- **CI that follows ns-3:** `latest-debug` and `latest-sanitized`. They move to
  a new ns-3 release when it is published here, so your CI meets it early.
- **CI that stays on one release:** `3.49-debug`. For the supported release the
  tag still moves when the image is rebuilt, for example with OS security
  fixes.
- **Anything that produces a published number:** an immutable tag, `3.49-optimized-<sha7>`,
  or the digest. It never changes.

To check that an image was built and signed by this repository's workflow
(cosign 3 or later):

```bash
cosign verify \
  --certificate-identity-regexp '^https://github\.com/swarm-routing/(sim|ns3)-containers/\.github/workflows/publish-images\.yml@refs/heads/main$' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  ghcr.io/swarm-routing/ns3-dev:3.49-debug
gh attestation verify oci://ghcr.io/swarm-routing/ns3-dev:3.49-debug --owner swarm-routing
```

[SECURITY.md](../../SECURITY.md#verifying-what-it-ships) explains both.

## Speed and disk

- **The pull is most of a short job**, and the unpacked image takes the
  runner's disk. The 3.49 Ubuntu images on 2026-12-27:

  | Profile | Download | On disk |
  |---|---|---|
  | `optimized` | 0.3 GB | 0.8 GB |
  | `debug` | 0.7 GB | 2.8 GB |
  | `sanitized` | 1.1 GB | 6.3 GB |

  GitHub lists 14 GB of disk for its standard Linux runners, so use one image
  per job, as the matrix above does. On your own runner, remove old images from
  time to time (`docker image prune -a` removes every image no container uses).
- **ns-3 itself must not be rebuilt.** The log's `[n/total]` counter is small,
  a few steps for a small module. Hundreds of steps mean that ns-3 is being
  compiled again, because its compile commands changed. So do not run
  `./ns3 configure` with other flags; `ns3-build-contrib` uses the image's own.
- **Do not leave ccache on the `PATH` before the build.** ns-3's CMake uses
  ccache whenever it finds it, which changes the compile command of every file
  and rebuilds all of ns-3.
- **What is cached:** ns-3 comes built in the image, so do not cache its tree.
  Your module is compiled from scratch in every job. For a small one that takes
  seconds; for a large one see [Caching your module's build](#caching-your-modules-build).
- **`--modules` with a stock module outside the image's list** compiles that
  module in every job. If you need it, [ask for it in the image](../../README.md#need-another-distribution-version-or-compiler).

## Caching your module's build

Worth it only when compiling your module takes longer than installing ccache.
A module of 15 source files (sim-tools' `routing-bench`, 3 build jobs) took 26 s
without ccache and 6 s with a full cache.

ccache must be used for your module and stay hidden from ns-3. Put this at the
top of your module's `CMakeLists.txt`; without the variable it does nothing:

```cmake
if(EXISTS "$ENV{MODULE_CCACHE}")
  set(CMAKE_CXX_COMPILER_LAUNCHER "$ENV{MODULE_CCACHE}")
endif()
```

The job then installs ccache in a directory CMake does not search, and keeps its
cache between runs:

```yaml
name: ns-3
on: [push, pull_request]

permissions:
  contents: read

jobs:
  cached:
    runs-on: ubuntu-latest
    timeout-minutes: 20
    container: ghcr.io/swarm-routing/ns3-dev:latest-debug
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - name: Install ccache where ns-3 does not find it
        timeout-minutes: 5
        run: |
          for _ in 1 2 3; do apt-get update --error-on=any && break; sleep 10; done
          apt-get install -y --no-install-recommends ccache
          mkdir -p /usr/local/lib/ccache
          mv /usr/bin/ccache /usr/local/lib/ccache/
      - uses: actions/cache@55cc8345863c7cc4c66a329aec7e433d2d1c52a9 # v6.1.0
        with:
          path: .ccache
          key: ccache-latest-debug-${{ github.sha }}
          restore-keys: ccache-latest-debug-
      - name: Build the module through ccache
        run: |
          export MODULE_CCACHE=/usr/local/lib/ccache/ccache
          export CCACHE_DIR="$PWD/.ccache" CCACHE_MAXSIZE=500M
          "$MODULE_CCACHE" --zero-stats
          ns3-build-contrib --test swarm-hello=test/fixtures/swarm-hello
          "$MODULE_CCACHE" --show-stats
```

- `/usr/local/lib/ccache` is on purpose: CMake also searches `/opt` and
  `/usr/local/bin`, and an ccache found there rebuilds all of ns-3.
- ccache compares the compiler, the flags and every included file, so a new
  image or a changed header is compiled again. Put the image's tag in `key` all
  the same: objects of another profile only fill the cache.
- `--show-stats` prints the hits. More files than your module has means that
  ns-3 found ccache.

## Benchmarks

Use the `optimized` profile, on an immutable tag, in a job you start by hand or
on a schedule. Keep it out of pull requests: it has no asserts and no logs, so
it hides the errors that CI is there to find, and timings on shared runners
vary.
