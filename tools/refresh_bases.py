#!/usr/bin/env python3
# Copyright (c) 2026 Daniel Joppi (https://github.com/swarm-routing)
# SPDX-License-Identifier: MIT OR GPL-2.0-only
"""Move the pinned base images to the digests their tags name now (#28).

    tools/refresh_bases.py [--write]

The bases are tools/ns3_matrix.py's BASES (<name>:<tag>@sha256:<digest>); the
Dockerfile's BASE_IMAGE default repeats Ubuntu's. Distributions republish a
tag with security fixes, and a pinned digest never follows by itself. Each
tag's current index digest is read anonymously from Docker Hub.

Prints one Markdown table row per base that moved, and nothing when every
digest is current; --write also rewrites the two files. A base that cannot be
read fails the run with nothing written. Run weekly by refresh-bases.yml.
"""

import argparse
import json
import os
import re
import sys
import urllib.request

import ns3_matrix

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
FILES = [os.path.join(ROOT, "tools", "ns3_matrix.py"), os.path.join(ROOT, "docker", "Dockerfile")]
PIN = re.compile(r"^([a-z0-9-]+):([A-Za-z0-9._-]+)@(sha256:[0-9a-f]{64})$")
ACCEPT = "application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json"


def current_digest(name, tag):
    """The index digest a Docker Hub official image's tag names now."""
    repo = f"library/{name}"
    with urllib.request.urlopen(
            f"https://auth.docker.io/token?service=registry.docker.io&scope=repository:{repo}:pull", timeout=30) as r:
        token = json.load(r)["token"]
    req = urllib.request.Request(f"https://registry-1.docker.io/v2/{repo}/manifests/{tag}", method="HEAD",
                                 headers={"Authorization": f"Bearer {token}", "Accept": ACCEPT})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.headers.get("Docker-Content-Digest", "")


def moved(bases, resolve=current_digest):
    """[(name:tag, old digest, new digest)] of the bases whose tag moved."""
    out = []
    for pin in bases.values():
        m = PIN.match(pin)
        if not m:
            raise ValueError(f"not <name>:<tag>@sha256:<digest>: {pin}")
        name, tag, old = m.groups()
        new = resolve(name, tag)
        if not re.fullmatch(r"sha256:[0-9a-f]{64}", new):
            raise ValueError(f"{name}:{tag}: the registry gave no digest ({new!r})")
        if new != old:
            out.append((f"{name}:{tag}", old, new))
    return out


def rewrite(changes, files):
    for path in files:
        with open(path, encoding="utf-8") as f:
            text = f.read()
        for ref, old, new in changes:
            text = text.replace(f"{ref}@{old}", f"{ref}@{new}")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)


def main(argv=None, resolve=current_digest, bases=None, files=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--write", action="store_true", help="rewrite tools/ns3_matrix.py and docker/Dockerfile")
    a = ap.parse_args(argv)
    changes = moved(ns3_matrix.BASES if bases is None else bases, resolve)
    for ref, old, new in changes:
        print(f"| `{ref}` | `{old}` | `{new}` |")
    if a.write and changes:
        rewrite(changes, FILES if files is None else files)
    return 0


if __name__ == "__main__":
    sys.exit(main())
