# Licensing

`swarm-routing/sim-containers` is licensed per directory, under the same rules as
[AntHocNet](https://github.com/swarm-routing/AntHocNet/blob/main/LICENSING.md), the source repository
([ADR-0028](https://github.com/swarm-routing/AntHocNet/blob/main/docs/adr/0028-core-is-dual-licensed.md)):

| Path | What | Licence |
|------|------|---------|
| `docker/` | the Dockerfile and `ns3-build-contrib` | `MIT OR GPL-2.0-only` |
| `test/*.sh` | the test-stage runner and its stages | `MIT OR GPL-2.0-only` |
| `tools/` | the matrix generator and its tests | `MIT OR GPL-2.0-only` |
| `tools/release/` | `dist.sh`: the release asset (`make dist`) | `MIT OR GPL-2.0-only` |
| `.github/workflows/` | image publishing and CI | `MIT OR GPL-2.0-only` |
| `test/fixtures/` | the test fixtures: an ns-3 contrib module and an ns-3 program | `GPL-2.0-only` |
| `test/fixtures/swarm-hello/` | the smoke stage's ns-3 contrib module | `GPL-2.0-only` |
| `test/fixtures/manet-canary/` | the integration stage's MANET program (public ns-3 APIs only) | `GPL-2.0-only` |
| `test/fixtures/protocol-hello/` | the protocol stage's ns-3 contrib module (on swarm-core and routing-bench) | `GPL-2.0-only` |
| `test/fixtures/profile-probe/` | the profile stage's probe program (public ns-3 APIs only) | `GPL-2.0-only` |
| `test/known-failures.txt`, `test/ns3-suites.txt`, `test/downstream.txt` | test data: expected upstream failures, the unit stage's module list, the downstream canary's consumers | `GPL-2.0-only` |
| `docs/guides/` | the guides for users of the images | `GPL-2.0-only` |
| `README.md`, `AGENTS.md`, `CLAUDE.md` | docs | `GPL-2.0-only` |
| the published images | contain ns-3 (GPL-2.0-only) and are distributed as GPL-2.0 | `GPL-2.0-only` |
| everything else | | `GPL-2.0-only` |

<!-- org-sync:begin licence-texts -->
Texts: [`LICENSE`](LICENSE) (GPL-2.0) and [`LICENSE-MIT`](LICENSE-MIT) (the
MIT option). Each source file states its licence in its
`SPDX-License-Identifier` line; CI checks it
(`swarm-routing/.github` `cmd/check-headers`; locally `make headers`).
<!-- org-sync:end licence-texts -->

## What this means in practice

- **The dual-licensed paths** (a simulator-free `core/`, the standalone
  tooling) may be used under MIT on their own — in another simulator, a routing
  daemon, firmware, or a closed product — keeping the copyright notice and the
  MIT text, or under GPL-2.0-only.
- **The ns-3 modules, the site, docs and data are GPL-2.0-only.** An ns-3
  module builds only inside a GPL-2.0 ns-3 tree, so an MIT option would change
  nothing for it.
- **The dependency only goes one way.** GPL code may use the dual-licensed
  parts; they never pull GPL-only code in. A `core/` file includes only the C++
  standard library and other `core/` files. CI enforces it.
- **Combined artifacts** (an ns-3 build, a published image, the site) are
  distributed under GPL-2.0; each dual-licensed file inside keeps its notice.
- **Contributions** to the dual-licensed paths are accepted under both
  licences; anywhere else under GPL-2.0-only. Code arriving from another
  project keeps its own licence and may only land where that licence fits
  (GPL-2.0-only code never in a dual path; third-party code, such as AntHocNet's
  vendored AOMDV/GPSR, only with its provenance recorded).
