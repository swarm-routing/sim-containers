# Copyright (c) 2026 Daniel Joppi (https://github.com/swarm-routing)
# SPDX-License-Identifier: MIT OR GPL-2.0-only
"""Tests for ns3_matrix.py: python3 -m unittest discover -s tools"""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(__file__))
import ns3_matrix as m  # noqa: E402

# git ls-remote shape, as upstream had it on 2026-11-01 (plus noise).
LS_REMOTE = [
    "aaa\trefs/tags/ns-3.36", "bbb\trefs/tags/ns-3.36.1", "ccc\trefs/tags/ns-3.36.1^{}",
    "ddd\trefs/tags/ns-3.37", "eee\trefs/tags/ns-3.38", "fff\trefs/tags/ns-3.39",
    "ggg\trefs/tags/ns-3.40", "hhh\trefs/tags/ns-3.41", "iii\trefs/tags/ns-3.42",
    "jjj\trefs/tags/ns-3.43", "kkk\trefs/tags/ns-3.44", "lll\trefs/tags/ns-3.45",
    "mmm\trefs/tags/ns-3.46", "nnn\trefs/tags/ns-3.46.1", "ooo\trefs/tags/ns-3.47",
    "ppp\trefs/tags/ns-3.48", "qqq\trefs/tags/ns-3.49", "rrr\trefs/tags/ns-3.50-RC1",
    "sss\trefs/tags/ns-3-dev-foo",
]


def run(tags, *args):
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write("\n".join(tags))
    out, err = io.StringIO(), io.StringIO()
    try:
        with redirect_stdout(out), redirect_stderr(err):
            m.main(["--tags-file", f.name, *args])
    finally:
        os.unlink(f.name)
    return json.loads(out.getvalue().splitlines()[0])["include"]


class Releases(unittest.TestCase):
    def test_newest_patch_per_minor(self):
        rel = m.releases(m.parse_tags(LS_REMOTE))
        self.assertEqual(rel[0], ("3.49", "3.49"))
        self.assertIn(("3.46", "3.46.1"), rel)
        self.assertIn(("3.36", "3.36.1"), rel)

    def test_rc_and_dev_tags_ignored(self):
        self.assertNotIn(50, m.parse_tags(LS_REMOTE))


class Supported(unittest.TestCase):
    """The automatic pipelines build only the release ns-3 supports: its latest."""

    def setUp(self):
        self.mx = run(LS_REMOTE, "--sha", "290685fdeadbeef")

    def test_only_the_latest_release(self):
        self.assertEqual({e["version"] for e in self.mx}, {"3.49"})
        # 4 ubuntu + 2 debian + 2 slim + 1 alpine + 2 patched (ubuntu debug, sanitized)
        self.assertEqual(len(self.mx), 11)
        alpine = [e for e in self.mx if e["os"] == "alpine"]
        self.assertEqual([(e["profile"], e["experimental"]) for e in alpine], [("debug", True)])
        self.assertFalse(any(e["experimental"] for e in self.mx if e["os"] != "alpine"))

    def test_new_release_replaces_it(self):
        mx = run(LS_REMOTE + ["ttt\trefs/tags/ns-3.50"])
        self.assertEqual({e["version"] for e in mx}, {"3.50"})

    def test_no_sanitized_or_optimized_outside_ubuntu(self):
        for e in self.mx:
            if e["profile"] in ("sanitized", "optimized"):
                self.assertEqual(e["os"], "ubuntu")

    def test_tags(self):
        def tags(os_, profile, variant="stock"):
            (e,) = [e for e in self.mx if (e["os"], e["profile"], e["variant"]) == (os_, profile, variant)]
            return e["tags"].split(), e["latest_tags"].split()
        self.assertEqual(tags("ubuntu", "default"),
                         (["3.49-default", "3.49", "3.49-default-290685f", "3.49-290685f"],
                          ["latest-default", "latest"]))
        self.assertEqual(tags("ubuntu", "sanitized"),
                         (["3.49-sanitized", "3.49-sanitized-290685f"], ["latest-sanitized"]))
        self.assertEqual(tags("slim", "default"),
                         (["3.49-slim-default", "3.49-slim", "3.49-slim-default-290685f", "3.49-slim-290685f"],
                          ["latest-slim-default", "latest-slim"]))
        self.assertEqual(tags("ubuntu", "sanitized", "patched"),
                         (["3.49-sanitized-patched", "3.49-sanitized-patched-290685f"],
                          ["latest-sanitized-patched"]))

    def test_patched_variant(self):
        # docs/adr/0002: beside the stock images, never under a stock tag.
        patched = [e for e in self.mx if e["variant"] == "patched"]
        self.assertEqual(sorted(e["name"] for e in patched), ["3.49-debug-patched", "3.49-sanitized-patched"])
        stock_tags = {t for e in self.mx if e["variant"] == "stock" for t in (e["tags"] + " " + e["latest_tags"]).split()}
        for e in patched:
            self.assertEqual(e["patches"], " ".join(m.PATCHES))
            self.assertRegex(e["sim_tools_commit"], r"^[0-9a-f]{40}$")
            self.assertTrue(e["cache"].endswith("-patched"), e["cache"])
            for t in (e["tags"] + " " + e["latest_tags"]).split():
                self.assertIn("-patched", t)
                self.assertNotIn(t, stock_tags)
        for e in self.mx:
            if e["variant"] == "stock":
                self.assertEqual((e["patches"], e["sim_tools_commit"]), ("", ""), e["name"])
        self.assertEqual(len({e["name"] for e in self.mx}), len(self.mx))
        self.assertEqual(len({e["cache"] for e in self.mx}), len(self.mx))

    def test_on_demand_release_has_no_patched_variant(self):
        self.assertFalse(any(e["variant"] == "patched" for e in run(LS_REMOTE, "--versions", "3.48")))

    def test_entries_carry_build_inputs(self):
        for e in self.mx:
            self.assertIn("@sha256:", e["base_image"])
        (e,) = [e for e in self.mx if e["name"] == "3.49-default"]
        self.assertEqual(e["cache"], "3.49-ubuntu-default")

    def test_pr_unit_set(self):
        # #87: on PRs the OS variants run the light unit group; Ubuntu keeps its profile's group.
        got = {e["name"]: e["pr_unit_set"] for e in self.mx}
        for e in self.mx:
            self.assertEqual(e["pr_unit_set"], "" if e["os"] == "ubuntu" else "light", e["name"])
        self.assertEqual(got["3.49-sanitized"], "")
        self.assertEqual(got["3.49-debug"], "")
        self.assertEqual(got["3.49-debian-debug"], "light")
        self.assertEqual(got["3.49-alpine-debug"], "light")

    def test_representatives(self):
        # tools/pr_tests.py: a PR that changes only test stages runs them on these.
        reps = sorted(e["name"] for e in self.mx if e["representative"])
        self.assertEqual(reps, ["3.49-alpine-debug", "3.49-debian-debug", "3.49-debug",
                                "3.49-optimized", "3.49-sanitized", "3.49-sanitized-patched",
                                "3.49-slim-default"])
        # Every base and every profile of the plan has one; one per base but Ubuntu.
        self.assertEqual({e["os"] for e in self.mx if e["representative"]}, {e["os"] for e in self.mx})
        self.assertEqual({e["profile"] for e in self.mx if e["representative"]},
                         {e["profile"] for e in self.mx})
        for os_ in ("debian", "slim", "alpine"):
            self.assertEqual(sum(e["representative"] for e in self.mx if e["os"] == os_), 1, os_)

    def test_on_demand_release_has_a_representative(self):
        mx = run(LS_REMOTE, "--versions", "3.36")
        self.assertEqual([e["profile"] for e in mx if e["representative"]], ["debug"])


class OnDemand(unittest.TestCase):
    """--versions builds any upstream release by hand (ubuntu x default, debug)."""

    def test_old_release_outside_any_window(self):
        mx = run(LS_REMOTE, "--versions", "3.36", "--sha", "abcdef0")
        self.assertEqual({e["version"] for e in mx}, {"3.36.1"})
        self.assertEqual({(e["os"], e["profile"]) for e in mx},
                         {("ubuntu", "default"), ("ubuntu", "debug")})
        (d,) = [e for e in mx if e["profile"] == "debug"]
        self.assertEqual(d["tags"].split(),
                         ["3.36-debug", "3.36.1-debug", "3.36-debug-abcdef0", "3.36.1-debug-abcdef0"])
        self.assertFalse(any("latest" in e["tags"] or e["latest_tags"] for e in mx))

    def test_full_version_and_minor_both_accepted(self):
        mx = run(LS_REMOTE, "--versions", "3.46.1,3.42")
        self.assertEqual({e["version"] for e in mx}, {"3.46.1", "3.42"})

    def test_supported_release_on_demand_gets_its_full_set(self):
        self.assertEqual(len(run(LS_REMOTE, "--versions", "3.49")), 11)

    def test_unknown_version_refused(self):
        with self.assertRaises(SystemExit):
            run(LS_REMOTE, "--versions", "3.99")


class TierLatest(unittest.TestCase):
    """--tier latest: the supported release's full set only (an OS security refresh, #29)."""

    def test_same_set_as_the_automatic_pipelines(self):
        self.assertEqual(run(LS_REMOTE, "--tier", "latest", "--sha", "290685f"),
                         run(LS_REMOTE, "--sha", "290685f"))

    def test_only_supported_entries_with_latest_tags(self):
        mx = run(LS_REMOTE, "--tier", "latest")
        self.assertEqual(len(mx), 11)
        self.assertEqual({e["version"] for e in mx}, {"3.49"})
        self.assertTrue(all(e["latest_tags"] for e in mx))

    def test_supported_release_named_explicitly(self):
        # The scanner (#30) dispatches refresh with versions=<that version>.
        for v in ("3.49", "3.49,3.49"):
            mx = run(LS_REMOTE, "--tier", "latest", "--versions", v)
            self.assertEqual(len(mx), 11)

    def test_refuses_an_older_release(self):
        # Invariant 16: a refresh never rebuilds history as a side effect.
        for v in ("3.48", "3.49,3.36"):
            with self.assertRaises(SystemExit):
                run(LS_REMOTE, "--tier", "latest", "--versions", v)

    def test_unknown_tier_refused(self):
        with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
            run(LS_REMOTE, "--tier", "all")


def suites(text):
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write(text)
    try:
        return m.check_suites(f.name)
    finally:
        os.unlink(f.name)


GROUPS = "full  core network wifi aodv\nlight core network\n"


class PrebuiltTestLibraries(unittest.TestCase):
    """docker/Dockerfile pre-builds the `full` group's test libraries on debug and sanitized."""

    def test_dockerfile_list_is_the_full_group(self):
        import re
        with open(os.path.join(os.path.dirname(__file__), "..", "docker", "Dockerfile")) as f:
            (mods,) = re.findall(r'^ARG NS3_TEST_MODULES="([^"]*)"$', f.read(), re.M)
        self.assertEqual(mods.split(";"), m.read_suites()[0]["full"])


class UnitShards(unittest.TestCase):
    """#86: the sanitized unit stage runs as N shards that cover its group exactly."""

    def test_repository_file_is_valid(self):
        self.assertEqual(m.check_suites(), [])

    def test_exact_cover_passes(self):
        self.assertEqual(suites(GROUPS + "split sanitized 2\nshard full 1/2 wifi\nshard full 2/2 core network aodv\n"), [])

    def test_missing_module_fails(self):
        errs = suites(GROUPS + "split sanitized 2\nshard full 1/2 wifi\nshard full 2/2 core network\n")
        self.assertTrue(any("missing: aodv" in e for e in errs), errs)

    def test_module_in_two_shards_fails(self):
        errs = suites(GROUPS + "split sanitized 2\nshard full 1/2 wifi core\nshard full 2/2 core network aodv\n")
        self.assertTrue(any("in two shards: core" in e for e in errs), errs)

    def test_foreign_module_fails(self):
        errs = suites(GROUPS + "split sanitized 2\nshard full 1/2 wifi mesh\nshard full 2/2 core network aodv\n")
        self.assertTrue(any("not in the group: mesh" in e for e in errs), errs)

    def test_missing_shard_fails(self):
        errs = suites(GROUPS + "split sanitized 3\nshard full 1/3 wifi\nshard full 2/3 core network aodv\n")
        self.assertTrue(any("needs shards 1..3" in e for e in errs), errs)

    def test_split_in_one_unit_job_needs_no_shards(self):
        self.assertEqual(suites(GROUPS + "split sanitized 1\n"), [])

    def test_unused_shard_lines_fail(self):
        errs = suites(GROUPS + "shard full 1/2 wifi\nshard full 2/2 core network aodv\n")
        self.assertTrue(any("no split line uses" in e for e in errs), errs)

    def test_suite_lines_are_not_groups(self):
        text = GROUPS + "main-only ns3-tcp-cubic\nrun-first wifi-gcr\nsplit sanitized 2\nshard full 1/2 wifi\nshard full 2/2 core network aodv\n"
        self.assertEqual(suites(text), [])
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write(text)
        try:
            self.assertFalse(set(m.SUITE_LINES) & set(m.read_suites(f.name)[0]))
        finally:
            os.unlink(f.name)

    def test_empty_suite_line_fails(self):
        for key in m.SUITE_LINES:
            errs = suites(GROUPS + f"{key}\n")
            self.assertTrue(any(f"{key} line names no suite" in e for e in errs), errs)

    def test_the_wrapped_runner_only_defers_and_reorders(self):
        """test/unit.sh's stand-in for the test runner, on a runner that lists five suites."""
        with open(os.path.join(os.path.dirname(m.SUITES), "unit.sh"), encoding="utf-8") as f:
            body = f.read().split("<<'EOF'\n", 1)[1].split("\nEOF\n", 1)[0]
        with tempfile.TemporaryDirectory() as d:
            def write(name, text):
                with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                    f.write(text)
                os.chmod(os.path.join(d, name), 0o755)

            def run(deferred, first, *args):
                write("unit-deferred.txt", deferred + "\n")
                write("unit-first.txt", first + "\n")
                p = subprocess.run([os.path.join(d, "runner"), *args], capture_output=True, text=True, timeout=60)
                return p.returncode, p.stdout.split()

            write("runner", body.replace("/tmp/", d + "/"))
            write("runner.real", '#!/bin/bash\n[ "$1" = --suite=b ] && { echo ran; exit 4; }\nprintf "%s\\n" a b c d e\nexit "${RC:-0}"\n')
            names = ("--print-test-name-list", "--test-type=unit")
            self.assertEqual(run("", "", *names), (0, list("abcde")))
            self.assertEqual(run("", "d\nb\nabsent\nd", *names), (0, list("dbace")))
            self.assertEqual(run("d", "d\nb", *names), (0, list("bace")))
            self.assertEqual(run("d", "d\nb", "--suite=b"), (4, ["ran"]))
            with mock.patch.dict(os.environ, RC="3"):
                self.assertEqual(run("", "d", *names)[0], 3)

    def test_parts(self):
        self.assertEqual(m.test_parts("debug", {"sanitized": 3}),
                         [{"part": "all", "stages": "", "unit_shard": ""}])
        self.assertEqual([p["part"] for p in m.test_parts("sanitized", {"sanitized": 1})], ["base", "unit"])
        parts = m.test_parts("sanitized", {"sanitized": 3})
        self.assertEqual([p["part"] for p in parts], ["base", "unit-1-of-3", "unit-2-of-3", "unit-3-of-3"])
        self.assertNotIn("unit", parts[0]["stages"].split(","))
        self.assertEqual(parts[0]["stages"].split(",") + ["unit"], m.STAGES)
        self.assertEqual({p["stages"] for p in parts[1:]}, {"unit"})

    def test_only_a_pull_request_shards_the_unit_stage(self):
        """Any other run (main before promote, golden rule 17) runs each image's whole unit group."""
        text = GROUPS + "split sanitized 2\nshard full 1/2 wifi\nshard full 2/2 core network aodv\n"
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write(text)
        self.addCleanup(os.unlink, f.name)
        with mock.patch.object(m, "read_suites", return_value=m.read_suites(f.name)):
            pr, main = run(LS_REMOTE, "--pull-request"), run(LS_REMOTE)
        for e in pr + main:
            stages = [s for p in e["test_parts"] for s in (p["stages"].split(",") if p["stages"] else m.STAGES)]
            self.assertEqual(set(stages), set(m.STAGES), e["name"])
        sanitized = [[p["unit_shard"] for p in e["test_parts"]] for e in pr if e["profile"] == "sanitized"]
        self.assertEqual(sanitized, [["", "1/2", "2/2"]] * 2)  # stock and patched
        self.assertEqual({p["unit_shard"] for e in main for p in e["test_parts"]}, {""})
        self.assertEqual([[p["part"] for p in e["test_parts"]] for e in main if e["profile"] == "sanitized"],
                         [["base", "unit"]] * 2)

    def test_test_matrix(self):
        mx = run(LS_REMOTE, "--sha", "290685fdeadbeef", "--pull-request")
        tm = m.test_matrix(mx)
        n = m.read_suites()[1].get("sanitized", 0)
        # every sanitized image (stock and patched) is split into a base part and n unit parts
        self.assertEqual(len(tm), len(mx) + n * sum(e["profile"] == "sanitized" for e in mx))
        names = [t["test_name"] for t in tm]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(all("test_parts" not in t for t in tm))
        for e in mx:
            self.assertEqual(sum(t["name"] == e["name"] for t in tm), len(e["test_parts"]))


class MissingOnly(unittest.TestCase):
    """--missing-only with a fake registry: no network (#149)."""

    REQUIRED = {"3.49-default", "3.49-debug", "3.49-sanitized", "3.49-optimized",
                "3.49-debian-default", "3.49-debian-debug", "3.49-slim-default", "3.49-slim-debug",
                "3.49-debug-patched", "3.49-sanitized-patched"}

    def missing_only(self, have, *args):
        asked = []

        def fake(image, tag):
            asked.append(tag)
            return tag in have

        with mock.patch.object(m, "published", fake):
            mx = run(LS_REMOTE, "--missing-only", *args)
        return mx, asked

    def test_own_tag_is_one_of_the_entry_tags(self):
        mx = run(LS_REMOTE + ["x\trefs/tags/ns-3.49.1"], "--sha", "290685fdeadbeef")
        self.assertEqual({e["version"] for e in mx}, {"3.49.1"})
        for e in mx:
            self.assertIn(m.own_tag(e), e["tags"].split())
        self.assertEqual({m.own_tag(e) for e in run(LS_REMOTE) if not e["experimental"]}, self.REQUIRED)

    def test_nothing_published(self):
        mx, _ = self.missing_only(set())
        self.assertEqual(len(mx), 11)

    def test_plain_tag_published_but_a_required_image_absent(self):
        # Run 50 (#64): :3.49 was promoted, the Debian and slim legs failed.
        have = (self.REQUIRED | {"3.49"}) - {"3.49-debian-debug"}
        mx, _ = self.missing_only(have)
        self.assertEqual(len(mx), 11)  # the whole release is rebuilt, not one image
        self.assertEqual({e["version"] for e in mx}, {"3.49"})

    def test_every_required_image_published(self):
        mx, asked = self.missing_only(self.REQUIRED | {"3.49", "3.49-alpine-debug"})
        self.assertEqual(mx, [])
        self.assertNotIn("3.49-alpine-debug", asked)

    def test_absent_alpine_alone_is_not_missing(self):
        # Alpine is experimental: it may never be published.
        mx, _ = self.missing_only(self.REQUIRED | {"3.49"})
        self.assertEqual(mx, [])

    def test_summary_names_the_missing_images(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "summary.md")
            self.missing_only(self.REQUIRED - {"3.49-debian-debug", "3.49-slim-default"}, "--summary", path)
            with open(path) as f:
                text = f.read()
            self.assertIn("`3.49-debian-debug`", text)
            self.assertIn("`3.49-slim-default`", text)
            self.assertNotIn("alpine", text)
            self.missing_only(self.REQUIRED, "--summary", path)
            with open(path) as f:
                self.assertIn("nothing to build", f.read()[len(text):])


if __name__ == "__main__":
    unittest.main()
