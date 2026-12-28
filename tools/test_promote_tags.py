# Copyright (c) 2026 Daniel Joppi (https://github.com/swarm-routing)
# SPDX-License-Identifier: MIT OR GPL-2.0-only
"""promote_tags.py against a fake registry: no docker, no network."""

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import promote_tags as pt  # noqa: E402

IMAGE, CANDIDATE = "ghcr.io/o/ns3-dev", "ghcr.io/o/ns3-dev-ci"
SHA = "eec083e" + "0" * 33
OLD, NEW, THIRD = ("sha256:" + c * 64 for c in "abc")
TAGS = ["3.49-optimized", "3.49-optimized-eec083e"]
RUN_TAG = "3.49-optimized-eec083e-r51062269048-1"


class Registry:
    """`docker buildx imagetools` on a {reference: digest} registry."""

    def __init__(self, tags=None, build_run="51062269048-1", error=None, miscopy=False, lag=()):
        self.tags = {f"{IMAGE}:{t}": d for t, d in (tags or {}).items()}
        self.labels = {pt.LABEL_REVISION: SHA, pt.LABEL_BUILD_RUN: build_run}
        self.error, self.miscopy, self.created = error, miscopy, []
        self.lag = list(lag)  # the first answers to a lookup after a create

    def __call__(self, cmd, *args):
        if cmd == "create":
            source = args[-1].split("@")[1]
            self.created = [a for a in args[:-1] if a != "-t"]
            self.tags.update({t: OLD if self.miscopy else source for t in self.created})
            return 0, "", ""
        ref, fmt = args[0], args[2]
        if self.created and self.lag:
            return self.lag.pop(0)
        if self.error and re.search(self.error, ref):
            return 1, "", "ERROR: unexpected status: 503 Service Unavailable"
        if fmt == "{{json .Image}}":
            return 0, json.dumps({"linux/amd64": {"config": {"Labels": self.labels}}}), ""
        if ref not in self.tags:
            return 1, "", f"ERROR: {ref}: not found"
        return 0, json.dumps({"digest": self.tags[ref]}), ""

    def named(self):
        return {t.split(":")[1]: d for t, d in self.tags.items()}


def setUpModule():
    pause = mock.patch.object(pt.time, "sleep")
    pause.start()
    unittest.addModuleCleanup(pause.stop)


def promote(reg, digest=NEW, tags=TAGS):
    return pt.promote(IMAGE, CANDIDATE, digest, SHA, tags, reg)


class Promote(unittest.TestCase):
    def test_a_new_commit_gets_its_sha7_tag_only(self):
        reg = Registry({"3.49-optimized": OLD})
        promote(reg)
        self.assertEqual(reg.named(), {t: NEW for t in TAGS})

    def test_a_refresh_of_a_built_commit_gets_a_run_tag_and_moves_no_pin(self):
        reg = Registry({t: OLD for t in TAGS})
        report = promote(reg)
        self.assertEqual(reg.named(), {TAGS[0]: NEW, TAGS[1]: OLD, RUN_TAG: NEW})
        self.assertIn(f"kept immutable pin `{TAGS[1]}` ({OLD})", report)
        self.assertIn(f"- `{RUN_TAG}`", report)

    def test_every_kept_pin_gets_its_own_run_tag(self):
        tags = ["3.46", "3.46.1", "3.46-eec083e", "3.46.1-eec083e"]
        reg = Registry({t: OLD for t in tags})
        promote(reg, tags=tags)
        self.assertEqual({t for t, d in reg.named().items() if d == NEW},
                         {"3.46", "3.46.1", "3.46-eec083e-r51062269048-1", "3.46.1-eec083e-r51062269048-1"})

    def test_rerunning_failed_jobs_repeats_the_same_tags(self):
        reg = Registry({t: OLD for t in TAGS})
        promote(reg)
        before = reg.named()
        promote(reg)
        self.assertEqual(reg.named(), before)

    def test_rerunning_all_jobs_builds_again_and_gets_another_run_tag(self):
        reg = Registry({TAGS[0]: NEW, TAGS[1]: OLD, RUN_TAG: NEW}, build_run="51062269048-2")
        promote(reg, digest=THIRD)
        self.assertEqual(reg.named(), {TAGS[0]: THIRD, TAGS[1]: OLD, RUN_TAG: NEW, RUN_TAG[:-1] + "2": THIRD})

    def refused(self, reg, message, **kw):
        before = reg.named()
        with self.assertRaisesRegex(pt.PromoteError, message):
            promote(reg, **kw)
        self.assertEqual((reg.created, reg.named()), ([], before))

    def test_a_run_tag_on_another_digest_stops_with_nothing_written(self):
        self.refused(Registry({TAGS[0]: OLD, TAGS[1]: OLD, RUN_TAG: THIRD}), "never moves")

    def test_a_lookup_error_is_not_an_absent_tag(self):
        self.refused(Registry(error="eec083e$"), "cannot tell whether")
        self.refused(Registry({t: OLD for t in TAGS}, error="-r51062269048-1$"), "cannot tell whether")

    def test_a_missing_build_run_label_stops_a_refresh(self):
        self.refused(Registry({t: OLD for t in TAGS}, build_run=""), "build-run label")

    def test_tags_without_an_immutable_one_are_refused(self):
        self.refused(Registry(), "no immutable", tags=TAGS[:1])

    def test_a_copy_with_another_digest_fails(self):
        with self.assertRaisesRegex(pt.PromoteError, f"is {OLD}, tested {NEW}"):
            promote(Registry(miscopy=True))


class Lag(unittest.TestCase):
    """GHCR's answers right after a push (run 52216986772, 3.49-debug)."""
    GONE = (1, "", f"ERROR: httpReadSeeker: failed open: content at https://ghcr.io/v2/o/ns3-dev/manifests/{NEW} "
                   "not found: not found")
    STALE = (0, json.dumps({"digest": OLD}), "")

    def test_a_late_answer_is_waited_for(self):
        for late in ([self.GONE], [self.STALE], [self.GONE, self.STALE, self.GONE]):
            with self.subTest(late=late):
                reg = Registry({"3.49-optimized": OLD}, lag=late)
                promote(reg)
                self.assertEqual(reg.named(), {t: NEW for t in TAGS})
                pt.copy(IMAGE, CANDIDATE, NEW, Registry(lag=late))

    def test_the_wait_ends(self):
        with self.assertRaisesRegex(pt.PromoteError, "cannot tell whether"):
            promote(Registry(lag=[self.GONE] * 50))
        with self.assertRaisesRegex(pt.PromoteError, f"is {OLD}, tested {NEW}"):
            promote(Registry(lag=[self.STALE] * 50))

    def test_a_lookup_before_the_push_is_not_repeated(self):
        reg = Registry(error="eec083e$")
        with mock.patch.object(pt.time, "sleep") as pause, self.assertRaises(pt.PromoteError):
            promote(reg)
        pause.assert_not_called()


class Copy(unittest.TestCase):
    def test_the_digest_is_copied_and_no_tag_is_set(self):
        reg = Registry({t: OLD for t in TAGS})
        before = reg.named()
        pt.copy(IMAGE, CANDIDATE, NEW, reg)
        self.assertEqual(reg.created, [f"{IMAGE}@{NEW}"])
        self.assertEqual({t: d for t, d in reg.named().items() if t in before}, before)

    def test_a_copy_that_is_not_there_afterwards_fails(self):
        with self.assertRaisesRegex(pt.PromoteError, "after the copy"):
            pt.copy(IMAGE, CANDIDATE, NEW, Registry(miscopy=True))
        with self.assertRaisesRegex(pt.PromoteError, "cannot tell whether"):
            pt.copy(IMAGE, CANDIDATE, NEW, Registry(error="@"))


class Order(unittest.TestCase):
    """Neither workflow may name a digest before its evidence is verified (#38)."""

    def test_the_tags_come_after_the_signature_both_attestations_and_the_check(self):
        flows = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".github", "workflows")
        order = ["promote_tags.py copy ", "cosign sign ", "- name: Attest provenance", "- name: Attest SBOM",
                 "cosign verify ", "promote_tags.py promote "]
        for name in ("publish-images.yml", "publish-protocol-images.yml"):
            with open(os.path.join(flows, name), encoding="utf-8") as f:
                lines = [line for line in f if not line.lstrip().startswith("#")]
            at = [[n for n, line in enumerate(lines) if step in line] for step in order]
            with self.subTest(workflow=name):
                self.assertEqual([len(a) for a in at], [1] * len(order))
                self.assertEqual(at, sorted(at))


class Pinned(unittest.TestCase):
    def pinned(self, tags):
        return pt.pinned(IMAGE, NEW, "3.49-optimized", Registry(tags))

    def test_the_sha7_tag(self):
        self.assertEqual(self.pinned({TAGS[1]: NEW}), TAGS[1])

    def test_the_run_tag(self):
        self.assertEqual(self.pinned({TAGS[1]: OLD, RUN_TAG: NEW}), RUN_TAG)

    def test_rolling_tags_only(self):
        self.assertIsNone(self.pinned({TAGS[0]: NEW, TAGS[1]: OLD}))


class Main(unittest.TestCase):
    def run_main(self, argv, reg):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}):
            return pt.main(argv, reg), out.getvalue(), err.getvalue()

    def test_exit_codes(self):
        common = ["--image", IMAGE, "--digest", NEW]
        go = ["promote", *common, "--candidate", CANDIDATE, "--sha", SHA, *TAGS]
        self.assertEqual(self.run_main(go, Registry())[0], 0)
        copy = ["copy", *common, "--candidate", CANDIDATE]
        self.assertEqual(self.run_main(copy, Registry())[0], 0)
        self.assertEqual(self.run_main(copy, Registry(miscopy=True))[0], 2)
        rc, _, err = self.run_main(go, Registry(error="eec083e$"))
        self.assertEqual((rc, err.startswith("::error::")), (2, True))
        ask = ["pinned", *common, "3.49-optimized"]
        self.assertEqual(self.run_main(ask, Registry({TAGS[1]: NEW}))[:2], (0, TAGS[1] + "\n"))
        self.assertEqual(self.run_main(ask, Registry({TAGS[1]: OLD}))[0], pt.NO_PIN)
        self.assertEqual(self.run_main(ask, Registry(error="eec083e$"))[0], 2)

    def test_only_the_manifests_own_not_found_is_an_absent_tag(self):
        ask = ["pinned", "--image", IMAGE, "--digest", NEW, "3.49-optimized"]
        ref = f"{IMAGE}:{TAGS[1]}"
        for text in ("ERROR: failed to do request: lookup ghcr.io: host not found",
                     "ERROR: error getting credentials: executable file not found in $PATH",
                     f"ERROR: failed to authorize {ref}: not found",
                     f"ERROR: {ref}-r1-1: not found", ""):
            reg = Registry()

            def broken(cmd, *args, reg=reg, text=text):
                if cmd == "inspect" and args[2] == "{{json .Manifest}}":
                    return 1, "", text
                return reg(cmd, *args)
            with self.subTest(stderr=text):
                self.assertEqual(self.run_main(ask, broken)[0], 2)
                with self.assertRaisesRegex(pt.PromoteError, "cannot tell whether"):
                    promote(broken)
                self.assertEqual(reg.created, [])

    def test_unexpected_inspect_output_is_an_error(self):
        ask = ["pinned", "--image", IMAGE, "--digest", NEW, "3.49-optimized"]
        for fmt in ("{{json .Manifest}}", "{{json .Image}}"):
            for text in ("", "null", "[]", "{}", '{"digest": null}', '{"digest": "latest"}', '{"config": 1}'):
                def odd(cmd, *args, fmt=fmt, text=text):
                    return (0, text, "") if args[2] == fmt else Registry({TAGS[1]: NEW})(cmd, *args)
                with self.subTest(fmt=fmt, output=text):
                    rc, _, err = self.run_main(ask, odd)
                    self.assertEqual((rc, err.startswith("::error::")), (2, True))

    def test_a_label_that_is_not_a_string_is_an_error(self):
        ask = ["pinned", "--image", IMAGE, "--digest", NEW, "3.49-optimized"]
        for label in (pt.LABEL_REVISION, pt.LABEL_BUILD_RUN):
            for value in (None, 7):
                reg = Registry({t: OLD for t in TAGS})
                reg.labels[label] = value
                with self.subTest(label=label, value=value):
                    rc, _, err = self.run_main(ask, reg)
                    self.assertEqual((rc, err.startswith("::error::")), (2, True))

    def test_a_docker_timeout_is_an_error_not_a_missing_pin(self):
        ask = ["pinned", "--image", IMAGE, "--digest", NEW, "3.49-optimized"]
        for e in (subprocess.TimeoutExpired("docker", 300), FileNotFoundError("docker")):
            with mock.patch.object(pt.subprocess, "run", side_effect=e):
                rc, _, err = self.run_main(ask, pt.docker)
            self.assertEqual((rc, err.startswith("::error::")), (2, True))


if __name__ == "__main__":
    unittest.main()
