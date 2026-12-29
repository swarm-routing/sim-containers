# Copyright (c) 2026 Daniel Joppi (https://github.com/swarm-routing)
# SPDX-License-Identifier: MIT OR GPL-2.0-only
"""test/run.sh's `labels` stage against a stub docker, and the 14 OCI keys in
the Dockerfiles and the publish workflows (#269, #270): no docker, no network."""

import json
import os
import re
import subprocess
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
OCI = "org.opencontainers.image."
KEYS = {"created", "authors", "url", "documentation", "source", "version", "revision", "vendor",
        "licenses", "ref.name", "title", "description", "base.digest", "base.name"}
REPO = "https://github.com/swarm-routing/sim-containers"
SECTION = REPO + "#the-protocol-ci-image-ns3-protocol-dev"
DIGEST = "sha256:" + "a" * 64
IMAGE = f"ghcr.io/o/ci@{DIGEST}"

# `docker image inspect --format '{{ index .Config.Labels "<key>" }}' IMAGE` and
# `docker buildx imagetools inspect --raw IMAGE`, from $LABELS and $ANNOTATIONS.
STUB = r"""#!/usr/bin/env python3
import json, os, re, sys
if sys.argv[1] == "image":
    print(json.loads(os.environ["LABELS"]).get(re.search(r'"(.*)"', sys.argv[4]).group(1), ""))
else:
    print(json.dumps({"manifests": [], "annotations": json.loads(os.environ["ANNOTATIONS"])}))
"""


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


# A commit of its own, reached through GIT_DIR: the release tarball these tests
# also run in (tools/release/dist.sh) is no git checkout.
COMMITTED, CREATED = "2026-12-01T01:30:00+02:00", "2026-11-30T23:30:00Z"
GIT = {}


def setUpModule():
    d = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(d.cleanup)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update({"GIT_DIR": os.path.join(d.name, "git"), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_AUTHOR_DATE": COMMITTED,
                "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com", "GIT_COMMITTER_DATE": COMMITTED})

    def git(*a):
        return subprocess.run(["git", *a], check=True, capture_output=True, text=True, env=env, cwd=d.name).stdout.strip()
    git("init", "-q", "--bare")
    GIT.update(dir=env["GIT_DIR"], rev=git("commit-tree", "-m", "t", git("hash-object", "-w", "-t", "tree", os.devnull)))


def protocol():
    """(labels, EXPECT_* environment) of a right ns3-protocol-dev image."""
    rev, created = GIT["rev"], CREATED
    tag = "3.49-debug-adapter2.2.0-swarmcore2.1.0-routingbench1.1.3"
    labels = {OCI + k: v for k, v in {
        "created": created, "authors": "swarm-routing (https://github.com/swarm-routing)", "url": SECTION,
        "documentation": SECTION, "source": REPO, "version": tag, "revision": rev, "vendor": "swarm-routing",
        "licenses": "GPL-2.0-only", "ref.name": tag, "title": "ns3-protocol-dev", "description": "d",
        "base.digest": DIGEST, "base.name": "ghcr.io/swarm-routing/ns3-dev:latest-debug"}.items()}
    env = {"EXPECT_IMAGE": "ns3-protocol-dev", "EXPECT_REVISION": rev, "EXPECT_REF_NAME": tag, "EXPECT_VERSION": "3.49",
           "EXPECT_BASE_NAME": labels[OCI + "base.name"], "EXPECT_BASE_DIGEST": DIGEST}
    return labels, env


class Labels(unittest.TestCase):
    def run_labels(self, labels, env, annotations=None):
        with tempfile.TemporaryDirectory() as d:
            stub = os.path.join(d, "docker")
            with open(stub, "w", encoding="utf-8") as f:
                f.write(STUB)
            os.chmod(stub, 0o755)
            base = {k: v for k, v in os.environ.items() if not k.startswith(("EXPECT_", "GITHUB_", "GIT_"))}
            p = subprocess.run(
                [os.path.join(ROOT, "test", "run.sh"), "--stages", "labels", IMAGE], capture_output=True, text=True,
                env={**base, **env, "GIT_DIR": GIT["dir"], "PATH": d + os.pathsep + os.environ["PATH"], "LABELS": json.dumps(labels),
                     "ANNOTATIONS": json.dumps({k: v for k, v in labels.items() if k.startswith(OCI)}
                                               if annotations is None else annotations)})
        return p.returncode, p.stdout + p.stderr

    def test_a_right_image_passes(self):
        rc, out = self.run_labels(*protocol())
        self.assertEqual(rc, 0, out)

    def test_every_missing_key_fails_with_no_expected_value(self):
        # no EXPECT_*: nothing to compare revision, created, base... with, yet each must be there
        # (the stage lists every failure, so one run covers all 14)
        rc, out = self.run_labels({}, {"EXPECT_IMAGE": "ns3-protocol-dev"})
        self.assertNotEqual(rc, 0)
        self.assertEqual(set(re.findall(r"FAIL  org\.opencontainers\.image\.([\w.]+) is missing or empty", out)), KEYS)

    def test_one_missing_unexpected_key_is_enough_to_fail(self):
        labels, _ = protocol()
        rc, out = self.run_labels({**labels, OCI + "base.digest": ""}, {"EXPECT_IMAGE": "ns3-protocol-dev",
                                                                      "EXPECT_REF_NAME": labels[OCI + "version"]})
        self.assertNotEqual(rc, 0)
        self.assertIn(f"{OCI}base.digest is missing or empty", out)

    def test_wrong_values_fail(self):
        labels, env = protocol()
        keys = {"created", "base.digest", "base.name", "ref.name", "version", "url", "documentation", "authors"}
        rc, out = self.run_labels({**labels, **{OCI + k: "wrong" for k in keys}}, env)
        self.assertNotEqual(rc, 0)
        self.assertEqual(set(re.findall(r"FAIL  org\.opencontainers\.image\.([\w.]+)='wrong', expected", out)), keys)

    def test_annotations_that_are_missing_or_differ_fail(self):
        labels, env = protocol()
        for annotations in ({}, {k: "other" for k in labels}):
            rc, out = self.run_labels(labels, env, annotations)
            self.assertNotEqual(rc, 0)
            self.assertEqual(set(re.findall(r"FAIL  index annotation org\.opencontainers\.image\.([\w.]+)=", out)), KEYS)


class Keys(unittest.TestCase):
    def test_both_dockerfiles_set_all_14(self):
        for path in ("docker/Dockerfile", "docker/protocol/Dockerfile"):
            self.assertEqual(set(re.findall(r'org\.opencontainers\.image\.([\w.]+)="', read(path))), KEYS, path)

    def test_both_workflows_annotate_all_14(self):
        for path in (".github/workflows/publish-images.yml", ".github/workflows/publish-protocol-images.yml"):
            self.assertEqual(set(re.findall(r"\$\{level\}:org\.opencontainers\.image\.([\w.]+)=", read(path))), KEYS, path)


if __name__ == "__main__":
    unittest.main()
