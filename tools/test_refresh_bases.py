# Copyright (c) 2026 Daniel Joppi (https://github.com/swarm-routing)
# SPDX-License-Identifier: MIT OR GPL-2.0-only
"""refresh_bases.py with a fake resolver: no network."""

import contextlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ns3_matrix  # noqa: E402
import refresh_bases as rb  # noqa: E402

A, B, C = ("sha256:" + c * 64 for c in "abc")
BASES = {"ubuntu": f"ubuntu:24.04@{A}", "debian": f"debian:13@{B}", "slim": f"debian:13-slim@{B}"}
TEXT = "".join(f'    "{k}": "{v}",\n' for k, v in BASES.items())


class RefreshBases(unittest.TestCase):
    def refresh(self, now, *args):
        """(stdout, the file afterwards) with each tag naming now[name:tag]."""
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "pins")
            with open(path, "w", encoding="utf-8") as f:
                f.write(TEXT)
            out = io.StringIO()
            try:
                with contextlib.redirect_stdout(out):
                    rb.main(list(args), lambda name, tag: now[f"{name}:{tag}"], BASES, [path])
            finally:
                with open(path, encoding="utf-8") as f:
                    self.after = f.read()
        return out.getvalue(), self.after

    CURRENT = {"ubuntu:24.04": A, "debian:13": B, "debian:13-slim": B}

    def test_current_digests_change_nothing(self):
        self.assertEqual(self.refresh(self.CURRENT, "--write"), ("", TEXT))

    def test_only_the_tag_that_moved_is_rewritten(self):
        out, text = self.refresh({**self.CURRENT, "debian:13": C}, "--write")
        self.assertEqual(out, f"| `debian:13` | `{B}` | `{C}` |\n")
        self.assertEqual(text, TEXT.replace(f"debian:13@{B}", f"debian:13@{C}"))
        self.assertIn(f"debian:13-slim@{B}", text)

    def test_without_write_it_only_reports(self):
        out, text = self.refresh({**self.CURRENT, "ubuntu:24.04": C})
        self.assertIn("ubuntu:24.04", out)
        self.assertEqual(text, TEXT)

    def test_no_digest_from_the_registry_writes_nothing(self):
        with self.assertRaises(ValueError):
            self.refresh({**self.CURRENT, "ubuntu:24.04": C, "debian:13-slim": ""}, "--write")
        self.assertEqual(self.after, TEXT)

    def test_the_real_pins_parse_and_the_dockerfile_default_is_ubuntus(self):
        self.assertEqual(rb.moved(ns3_matrix.BASES, lambda name, tag: next(
            p.split("@")[1] for p in ns3_matrix.BASES.values() if p.startswith(f"{name}:{tag}@"))), [])
        with open(rb.FILES[1], encoding="utf-8") as f:
            self.assertIn(f"ARG BASE_IMAGE={ns3_matrix.BASES['ubuntu']}\n", f.read())


if __name__ == "__main__":
    unittest.main()
