#!/usr/bin/env python3
# Copyright (c) 2026 Daniel Joppi (https://github.com/swarm-routing)
# SPDX-License-Identifier: MIT OR GPL-2.0-only
"""Render the rolling issue of the CVEs no OS refresh fixes.

    python3 tools/unfixed_cves.py --tags tags.txt --run-url URL --body body.md --full full.md REPORT.json...

os-refresh.yml scans the latest-* images once a day (Trivy, JSON, one report
per image, named <tag>.json) and rebuilds them for a fixable vulnerability of
MEDIUM or higher in an OS package. Every other finding is only listed, in one issue that is
rewritten at each scan (sim-containers#30; maintainer decision 2026-11-01 on
sim-containers#27): a finding without a fixed version, whatever its severity,
a LOW or UNKNOWN one even when a fix exists, and one outside the OS packages
(gcovr's Python packages), which no refresh updates.

One row per base, installed version, severity, fix and set of CVEs, worst severity
first, naming every package that has them. --body is the issue text, cut at whole rows to
LIMIT characters (GitHub refuses more than 65536) and saying how many rows it
left out; --full has every row, for the step summary. An image in --tags
without a report is named, so a missing scan does not read as a clean one.

Prints the number of distinct CVEs listed. An unreadable report is an error
(exit 1, nothing written): the issue then keeps its last text.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

SEVERITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN")
REFRESHED = ("CRITICAL", "HIGH", "MEDIUM")  # rebuilt for when a fix exists
LIMIT = 60000
HEAD = "| Severity | Package | Installed | Fix | Base | CVEs |\n|---|---|---|---|---|---|\n"


def cell(text):
    """A value from a report, safe inside a table cell and unable to mention anyone."""
    return re.sub(r"[^\w.+:~/ -]", "", str(text))


def read(path):
    """(base, [(severity, package, version, fix, cve)]) of one Trivy JSON report."""
    with open(path, encoding="utf-8") as f:
        report = json.load(f)
    system = report["Metadata"]["OS"]
    found = []
    for result in report.get("Results") or []:
        for v in result.get("Vulnerabilities") or []:
            severity = v["Severity"] if v["Severity"] in SEVERITIES else "UNKNOWN"
            fix = v.get("FixedVersion") or "none"
            if v.get("FixedVersion") and severity in REFRESHED:
                if result["Class"] == "os-pkgs":
                    continue
                fix += " - no refresh covers it"
            found.append((severity, v["PkgName"], v["InstalledVersion"], fix, v["VulnerabilityID"]))
    return f"{system['Family']} {system['Name']}", found


def rows(reports):
    """The table's rows, worst severity first, and the distinct CVEs per severity."""
    found_in, cves = {}, {s: set() for s in SEVERITIES}
    for base, found in reports:
        for severity, package, version, fix, cve in found:
            found_in.setdefault((SEVERITIES.index(severity), base, version, fix, package), set()).add(cve)
            cves[severity].add(cve)
    # Debian and Ubuntu split one source into many packages, each reported
    # with the same CVEs (binutils: 8): one row for them all.
    groups = {}
    for (rank, base, version, fix, package), ids in found_in.items():
        groups.setdefault((rank, base, version, fix, tuple(sorted(ids))), []).append(package)
    lines = []
    for (rank, base, version, fix, ids), packages in sorted(groups.items(), key=lambda g: (g[0][0], sorted(g[1]), g[0])):
        lines.append(f"| {SEVERITIES[rank]} | {', '.join(cell(p) for p in sorted(packages))} | {cell(version)} "
                     f"| {cell(fix)} | {cell(base)} | {len(ids)}: {', '.join(cell(i) for i in ids)} |\n")
    return lines, cves


def render(reports, missing, run_url, limit=None):
    lines, cves = rows(reports)
    total = len(set().union(*cves.values()))
    out = (
        "Rewritten by every daily scan of the `latest-*` images (`os-refresh.yml`, #30); do not edit it by hand.\n\n"
        "These CVEs start no rebuild: there is no fixed version yet, the severity is LOW or UNKNOWN, or the package is not "
        "one of the distribution's, which no refresh updates. A fixable one of MEDIUM or higher in a distribution package "
        "is not listed: it is eligible for a refresh (#218); the scan's run says whether one started. "
        "`linux-libc-dev` holds the kernel's headers only: the images run no kernel of their own.\n\n"
        f"[Last scan]({run_url}): {len(reports)} images, {total} CVEs ("
        + ", ".join(f"{s} {len(cves[s])}" for s in SEVERITIES) + "; one CVE can have a different severity per base).\n\n")
    if missing:
        out += f"**Not scanned this time:** {', '.join(f'`{cell(t)}`' for t in missing)}.\n\n"
    if not lines:
        return out + ("No such CVE in the images scanned.\n" if missing else "No such CVE today.\n"), total
    out += HEAD
    shown = 0
    for line in lines:
        if limit and len(out) + len(line) > limit:
            break
        out += line
        shown += 1
    if shown < len(lines):
        out += (f"\n{len(lines) - shown} of {len(lines)} rows, the least severe, do not fit in an issue: "
                f"they are in the summary of the [last scan]({run_url}).\n")
    return out, total


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--tags", required=True, help="file with the tags the scan was to cover, one per line")
    ap.add_argument("--run-url", required=True)
    ap.add_argument("--body", required=True, help="where to write the issue text")
    ap.add_argument("--full", required=True, help="where to write the text with every row")
    ap.add_argument("reports", nargs="+", help="Trivy JSON reports, <tag>.json")
    a = ap.parse_args(argv)
    with open(a.tags, encoding="utf-8") as f:
        tags = f.read().split()
    try:
        reports = [read(p) for p in a.reports]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        sys.exit(f"unfixed_cves: not a Trivy image report: {type(e).__name__}: {e}")
    scanned = {os.path.basename(p).removesuffix(".json") for p in a.reports}
    missing = [t for t in tags if t not in scanned]
    for path, limit in ((a.body, LIMIT), (a.full, None)):
        text, total = render(reports, missing, a.run_url, limit)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    print(total)
    return 0


if __name__ == "__main__":
    sys.exit(main())
