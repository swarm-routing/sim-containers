# Copyright (c) 2026 Daniel Joppi (https://github.com/swarm-routing)
# SPDX-License-Identifier: MIT OR GPL-2.0-only
"""test/downstream.sh's gate column, against a stub of the org's script."""

import os
import subprocess
import tempfile
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
WRAPPER = os.path.join(ROOT, "test", "downstream.sh")
# Keeps the list it was given; reports the consumers named in STUB_FAIL as failing.
STUB = """cp "$DOWNSTREAM_FILE" "$STUB_SEEN"
for n in $STUB_FAIL; do echo "$n o/$n@abc exit 1" >> "$DOWNSTREAM_FAILED"; done
exit "$STUB_RC"
"""
LIST = """# a comment | with | bars
old | o/old@main | 3.42+ | gating | old=old | | | bash run.sh
new | o/new@main | 3.42+ | advisory | new=new/ns3 | | |
"""


class Downstream(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        os.makedirs(self.path("tools/downstream"))
        self.write("tools/downstream/downstream.sh", STUB)

    def path(self, name):
        return os.path.join(self.dir, name)

    def write(self, name, text):
        with open(self.path(name), "w", encoding="utf-8") as f:
            f.write(text)

    def read(self, name):
        if not os.path.exists(self.path(name)):
            return ""
        with open(self.path(name), encoding="utf-8") as f:
            return f.read()

    def run_wrapper(self, *args, text=LIST, fail="", rc=0):
        self.write("list.txt", text)
        env = {**os.environ, "ORG_TOOLS_DIR": self.dir, "DOWNSTREAM_FILE": self.path("list.txt"),
               "DOWNSTREAM_FAILED": self.path("failed"), "GITHUB_STEP_SUMMARY": self.path("summary"),
               "STUB_SEEN": self.path("seen"), "STUB_FAIL": fail, "STUB_RC": str(rc)}
        return subprocess.run(["bash", WRAPPER, *(args or ["image"])], env=env,
                              capture_output=True, text=True, timeout=60)

    def test_the_org_script_gets_the_list_without_the_gate_column(self):
        self.assertEqual(self.run_wrapper().returncode, 0)
        rows = [[c.strip() for c in line.split("|")] for line in self.read("seen").splitlines()[1:]]
        self.assertEqual(rows, [["old", "o/old@main", "3.42+", "old=old", "", "", "bash run.sh"],
                                ["new", "o/new@main", "3.42+", "new=new/ns3", "", "", ""]])

    def test_a_gating_failure_fails(self):
        self.assertEqual(self.run_wrapper(fail="old new", rc=1).returncode, 1)
        self.assertEqual(self.read("failed"), "old o/old@abc exit 1\nnew o/new@abc advisory: exit 1\n")

    def test_an_advisory_failure_alone_warns_and_passes(self):
        p = self.run_wrapper(fail="new", rc=1)
        self.assertEqual(p.returncode, 0)
        self.assertIn("::warning::downstream: new failed", p.stdout)
        self.assertEqual(self.read("failed"), "new o/new@abc advisory: exit 1\n")

    def test_a_failure_that_names_no_consumer_fails(self):
        self.assertEqual(self.run_wrapper(rc=128).returncode, 128)

    def test_a_run_cut_short_after_an_advisory_failure_fails(self):
        for rc in (2, 137, 143):
            self.assertEqual(self.run_wrapper(fail="new", rc=rc).returncode, rc)

    def test_a_second_argument_is_refused(self):
        # The org script would read it as the list, unchecked.
        for args in (("--check", "other.txt"), ("image", "other.txt")):
            p = self.run_wrapper(*args)
            self.assertEqual((p.returncode, p.stderr[:6]), (2, "usage:"))
        self.assertEqual(self.read("seen"), "")

    def test_check_names_the_advisory_consumers(self):
        self.assertIn("advisory: new;", self.run_wrapper("--check").stdout)
        self.assertIn("advisory: none;", self.run_wrapper("--check", text=LIST.replace("advisory", "gating")).stdout)
        self.assertEqual(self.run_wrapper("--check", rc=1).returncode, 1)

    def test_check_refuses_a_bad_gate_column(self):
        for text, message in ((LIST.replace("advisory", "maybe"), 'list.txt:3: gate "maybe"'),
                              (LIST.replace(" gating |", ""), "list.txt:2: 7 columns, not 8")):
            p = self.run_wrapper("--check", text=text)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn(message, p.stderr)


if __name__ == "__main__":
    unittest.main()
