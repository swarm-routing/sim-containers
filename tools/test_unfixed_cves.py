# Copyright (c) 2026 Daniel Joppi (https://github.com/swarm-routing)
# SPDX-License-Identifier: MIT OR GPL-2.0-only
"""Tests for unfixed_cves.py: python3 -m unittest discover -s tools"""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(__file__))
import unfixed_cves as u  # noqa: E402


def vuln(cve, severity, package="curl", version="8.5.0", fixed=None):
    v = {"VulnerabilityID": cve, "Severity": severity, "PkgName": package, "InstalledVersion": version}
    return {**v, "FixedVersion": fixed} if fixed else v


def report(*vulns, os_=("ubuntu", "24.04")):
    return {"Metadata": {"OS": {"Family": os_[0], "Name": os_[1]}},
            "Results": [{"Class": "os-pkgs", "Vulnerabilities": list(vulns)}, {"Class": "lang-pkgs"}]}


class Unfixed(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name

    def path(self, name):
        return os.path.join(self.dir, name)

    def run_main(self, reports, tags=None):
        """(count printed, body, full) for {tag: report}."""
        with open(self.path("tags.txt"), "w") as f:
            f.write("\n".join(tags or reports) + "\n")
        for tag, r in reports.items():
            with open(self.path(tag + ".json"), "w") as f:
                f.write(r if isinstance(r, str) else json.dumps(r))
        out = io.StringIO()
        with redirect_stdout(out):
            u.main(["--tags", self.path("tags.txt"), "--run-url", "https://example.org/run/1",
                    "--body", self.path("body.md"), "--full", self.path("full.md"),
                    *(self.path(t + ".json") for t in reports)])
        with open(self.path("body.md")) as b, open(self.path("full.md")) as f:
            return int(out.getvalue()), b.read(), f.read()

    def table(self, text):
        return [line for line in text.splitlines() if line.startswith("| ") and not line.startswith("| Severity")]

    def test_a_row_has_package_version_and_severity_and_the_worst_comes_first(self):
        n, body, _ = self.run_main({"latest-debug": report(
            vuln("CVE-1", "LOW", "zlib1g", "1.3"), vuln("CVE-2", "CRITICAL"), vuln("CVE-3", "HIGH", "tar", "1.35"))})
        self.assertEqual(n, 3)
        self.assertEqual(self.table(body), [
            "| CRITICAL | curl | 8.5.0 | none | ubuntu 24.04 | 1: CVE-2 |",
            "| HIGH | tar | 1.35 | none | ubuntu 24.04 | 1: CVE-3 |",
            "| LOW | zlib1g | 1.3 | none | ubuntu 24.04 | 1: CVE-1 |"])

    def test_what_the_refresh_fixes_is_not_listed_but_a_fixable_low_is(self):
        n, body, _ = self.run_main({"latest-debug": report(
            vuln("CVE-1", "MEDIUM", fixed="9"), vuln("CVE-2", "CRITICAL", fixed="9"), vuln("CVE-3", "LOW", fixed="9"))})
        self.assertEqual(n, 1)
        self.assertNotIn("CVE-1", body)
        self.assertNotIn("CVE-2", body)
        self.assertEqual(self.table(body), ["| LOW | curl | 8.5.0 | 9 | ubuntu 24.04 | 1: CVE-3 |"])

    def test_a_fixable_finding_outside_the_os_packages_is_listed(self):
        # os-refresh counts os-pkgs only: without a row nothing would name it
        r = report()
        r["Results"][1]["Vulnerabilities"] = [vuln("CVE-1", "HIGH", "lxml", "5.0", fixed="5.1, 6.0")]
        n, body, _ = self.run_main({"latest-debug": r})
        self.assertEqual(n, 1)
        self.assertEqual(self.table(body), [
            "| HIGH | lxml | 5.0 | 5.1 6.0 - no refresh covers it | ubuntu 24.04 | 1: CVE-1 |"])

    def test_packages_with_the_same_version_and_cves_share_a_row(self):
        _, body, _ = self.run_main({"latest-debug": report(
            vuln("CVE-1", "LOW", "libctf0", "2.42"), vuln("CVE-1", "LOW", "binutils", "2.42"),
            vuln("CVE-2", "LOW", "tar", "2.42"))})
        self.assertEqual(self.table(body), [
            "| LOW | binutils, libctf0 | 2.42 | none | ubuntu 24.04 | 1: CVE-1 |",
            "| LOW | tar | 2.42 | none | ubuntu 24.04 | 1: CVE-2 |"])

    def test_images_of_one_base_share_a_row_and_other_bases_have_their_own(self):
        same = report(vuln("CVE-1", "HIGH"))
        n, body, _ = self.run_main({"latest-debug": same, "latest-default": same,
                                    "latest-slim-debug": report(vuln("CVE-1", "HIGH"), os_=("debian", "13.8"))})
        self.assertEqual(n, 1)
        self.assertEqual(len(self.table(body)), 2)

    def test_an_image_without_a_report_is_named(self):
        _, body, _ = self.run_main({"latest-debug": report()}, tags=["latest-debug", "latest-alpine-debug"])
        self.assertIn("**Not scanned this time:** `latest-alpine-debug`.", body)
        self.assertNotIn("No such CVE today", body)

    def test_no_finding(self):
        n, body, _ = self.run_main({"latest-debug": report()})
        self.assertEqual(n, 0)
        self.assertIn("No such CVE today.", body)
        self.assertNotIn("Not scanned", body)

    def test_a_long_list_is_cut_at_a_row_and_says_so_and_the_full_text_has_it_all(self):
        many = [vuln(f"CVE-2026-{i}", "LOW", f"package{i}", "1.0") for i in range(3000)]
        n, body, full = self.run_main({"latest-debug": report(vuln("CVE-1", "HIGH"), *many)})
        self.assertEqual(n, 3001)
        self.assertLess(len(body), 65536)
        shown = self.table(body)
        self.assertIn("CVE-1 |", shown[0])
        self.assertTrue(all(line.endswith(" |") for line in shown))
        self.assertIn(f"{3001 - len(shown)} of 3001 rows", body)
        self.assertEqual(len(self.table(full)), 3001)

    def test_a_report_cannot_break_the_table_or_mention_anyone(self):
        _, body, _ = self.run_main({"latest-debug": report(vuln("CVE-1", "HIGH", "a|b\n@someone<!--", "`1`"))})
        self.assertEqual(self.table(body), ["| HIGH | absomeone-- | 1 | none | ubuntu 24.04 | 1: CVE-1 |"])

    def test_an_unreadable_report_writes_nothing(self):
        for bad in ("", "[]", '{"Metadata": {}}'):
            with self.subTest(bad=bad), self.assertRaises(SystemExit) as e:
                self.run_main({"latest-debug": bad})
            self.assertIn("not a Trivy image report", str(e.exception))
            self.assertFalse(os.path.exists(self.path("body.md")))


if __name__ == "__main__":
    unittest.main()
