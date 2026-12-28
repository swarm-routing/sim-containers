# Security Policy

`swarm-routing/sim-containers` is the org's ns-3 development images (`ghcr.io/swarm-routing/ns3-dev`), used by every repository's CI. This document records its
security posture honestly; it promises nothing the code does not do. The
org-wide policy is [swarm-routing/.github SECURITY.md](https://github.com/swarm-routing/.github/blob/main/SECURITY.md).

## Trust boundary

<!-- Which input is untrusted, the only code that parses it, and what that
code guarantees. A protocol: its wire-format decoder (org invariant 3). A
tool: the parsers of files it reads. If nothing parses untrusted input, say
so in one line. -->
The build inputs: base images pinned by digest, actions pinned by commit SHA,
and the ns-3 source fetched from upstream's release tag. Images are published
only from `main`; a pull request's candidate goes to `ns3-dev-ci` and is
deleted after its run.

## Known, by-design limitations (out of scope)

- The images run as root: they are development and CI images (Trivy DS-0002 is
  accepted in `.trivyignore`).
- ns-3 is research software and is not hardened.
- Older ns-3 releases, built on demand, get no OS security refresh.
- The Alpine base is experimental.
- Known findings: the README's "Known issues and findings", #35 and #49.

<!-- org-sync:begin reporting -->
## Reporting a vulnerability

Report privately through GitHub's private vulnerability reporting: the
repository's **Security** tab, then **Report a vulnerability**. If that is
not available, open an issue that only asks for a private contact, and put
no vulnerability details in it. This is a research project maintained on a
best-effort basis: expect an acknowledgement within a few days, not an SLA.
<!-- org-sync:end reporting -->

## Verifying what it ships

```bash
cosign verify \
  --certificate-identity-regexp '^https://github\.com/swarm-routing/(sim|ns3)-containers/\.github/workflows/publish-images\.yml@refs/heads/main$' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com \
  ghcr.io/swarm-routing/ns3-dev:<tag>
gh attestation verify oci://ghcr.io/swarm-routing/ns3-dev:<tag> --owner swarm-routing
```

The first check is the signature; the second, the build provenance. The
signatures are in the Sigstore bundle format, so `cosign verify` needs
cosign 3 or later (cosign 2 reports "no signatures found"). Images signed
since the repository was renamed (2026-11-22) carry the identity
`https://github.com/swarm-routing/sim-containers/.github/workflows/publish-images.yml@refs/heads/main`,
older ones the same path under `ns3-containers`; the expression accepts
exactly those two, and `--certificate-identity` with the first one checks a
current image alone. The
CycloneDX SBOM is attested the same way: add
`--predicate-type https://cyclonedx.org/bom`. For a
published number, pin an immutable `-<sha7>` tag or a digest, never a
rolling tag.

A [release](https://github.com/swarm-routing/sim-containers/releases) ships
the image pipeline's source tarball, `SHA256SUMS`, a CycloneDX SBOM, and the
build provenance as a Sigstore bundle for offline checks. The files carry the
name the repository had when the release was built, and `--repo` takes that
same name; set `NAME` and `VERSION` to the release you downloaded:

```bash
NAME=sim-containers VERSION=1.1.0   # v1.0.0: NAME=ns3-containers VERSION=1.0.0
SIGNER=swarm-routing/.github/.github/workflows/reusable-release.yml
grep " ${NAME}-${VERSION}.tar.gz$" SHA256SUMS | sha256sum -c -
gh attestation verify "${NAME}-${VERSION}.tar.gz" --repo "swarm-routing/${NAME}" --signer-workflow "$SIGNER"
# offline: fetch the trusted root while online (gh attestation trusted-root > trusted_root.jsonl)
gh attestation verify "${NAME}-${VERSION}.tar.gz" --repo "swarm-routing/${NAME}" --signer-workflow "$SIGNER" \
  --bundle "${NAME}-${VERSION}.sigstore.json" --custom-trusted-root trusted_root.jsonl
# the SBOM file: prints true, exit 0, only when it equals the signed one
gh attestation verify "${NAME}-${VERSION}.tar.gz" --repo "swarm-routing/${NAME}" --signer-workflow "$SIGNER" \
  --predicate-type https://cyclonedx.org/bom --format json > signed.json &&
  jq -ne --slurpfile signed signed.json --slurpfile file "${NAME}-${VERSION}.cdx.json" \
    '($file | length) == 1 and any($signed[0][]; .verificationResult.statement.predicate == $file[0])'
```

The signer is the org's reusable release workflow, not this repository, so
each command names it with `--signer-workflow`. The SBOM's attestation is
signed for the tarball and contains the SBOM: verifying it alone says nothing
about the downloaded `.cdx.json`, so the last command compares the two
(it needs `jq`). The offline bundle holds the provenance only.
