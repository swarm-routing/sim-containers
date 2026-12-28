#!/usr/bin/env python3
# Copyright (c) 2026 Daniel Joppi (https://github.com/swarm-routing)
# SPDX-License-Identifier: MIT OR GPL-2.0-only
"""Tag a tested digest, never moving an immutable tag (#356).

    tools/promote_tags.py copy --image IMAGE --candidate CANDIDATE
        --digest sha256:...
    tools/promote_tags.py promote --image IMAGE --candidate CANDIDATE
        --digest sha256:... --sha COMMIT TAG...
    tools/promote_tags.py pinned --image IMAGE --digest sha256:... TAG

The promote step of publish-images.yml and publish-protocol-images.yml.
Every published digest gets at least one immutable tag:

  <tag>-<sha7>                      the first digest promoted from a commit
  <tag>-<sha7>-r<run id>-<attempt>  a later digest of the same commit (an OS
                                    refresh, a dispatch, a re-run of all jobs)

The suffix is the image's own build-run label, the run and attempt that built
it, so it names one build: "re-run failed jobs" promotes the same digest to
the same tag, and "re-run all jobs", which builds again, gets a new one.

`copy` puts the candidate into the published package by digest, with no tag,
so that it is signed, attested and verified there before `promote` gives it a
name (#38). A run that fails in between leaves an untagged digest nobody
pulls. A temporary tag would have to be removed again, and GHCR cannot: it
deletes a whole version, the digest with every tag on it.

`promote` copies the candidate to its tags (`imagetools create`, no rebuild)
and reads each one back, for up to a minute, since GHCR can lag behind a push. TAG... are the matrix entry's tags; those ending in
-<sha7> are immutable, the others roll. All tags are looked up before any is
written, and only one the registry confirms absent is new: any other lookup
error, or a run tag that names another digest, stops the promotion with
nothing written. The report goes to $GITHUB_STEP_SUMMARY.

`pinned` prints the immutable tag of a published digest, TAG being its rolling
versioned tag (e.g. 3.49-optimized), from the digest's own labels; exit 3
when the registry confirms it has none. Any error exits 2, and never 3: a
failed lookup is not a missing tag (1 is Python's own, an uncaught exception).
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time

LABEL_REVISION = "org.opencontainers.image.revision"
LABEL_BUILD_RUN = "io.github.swarm-routing.build-run"


NO_PIN = 3  # `pinned`'s exit code for a digest with no immutable tag
READ_BACK = (2, 4, 8, 16, 30)  # seconds before each new try to read a fresh push back


class PromoteError(Exception):
    pass


def docker(*args):
    try:
        p = subprocess.run(["docker", "buildx", "imagetools", *args], capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise PromoteError(f"docker buildx imagetools {args[0]}: {e}") from e
    return p.returncode, p.stdout, p.stderr


def digest_of(ref, run=docker):
    """The digest a reference names, None when the registry confirms it absent.

    Only buildx's answer for exactly this manifest counts as absent; "not found"
    in any other error (a host, a token, a credential helper) does not."""
    rc, out, err = run("inspect", ref, "--format", "{{json .Manifest}}")
    if rc == 0:
        return read(ref, out, lambda manifest: re.fullmatch(r"sha256:[0-9a-f]{64}", manifest["digest"])[0])
    if err.strip().split("\n")[-1] == f"ERROR: {ref}: not found":
        return None
    raise PromoteError(f"cannot tell whether {ref} exists: {err.strip()}")


def read(ref, out, pick):
    """pick(the JSON an inspect printed); output of another shape is an error."""
    try:
        return pick(json.loads(out))
    except (ValueError, LookupError, TypeError, AttributeError, StopIteration) as e:
        raise PromoteError(f"unexpected inspect output for {ref}: {e!r}") from e


def labels_of(ref, run=docker):
    rc, out, err = run("inspect", ref, "--format", "{{json .Image}}")
    if rc != 0:
        raise PromoteError(f"cannot inspect {ref}: {err.strip()}")

    def labels(img):
        if "config" not in img:  # an index: one config per platform, same labels
            img = next(iter(img.values()))
        found = (img.get("config") or {}).get("Labels") or {}
        return {k: v for k, v in found.items() if isinstance(v, str)}
    return read(ref, out, labels)


def run_suffix(labels, ref):
    """-r<run id>-<attempt>, from the build-run label."""
    build_run = labels.get(LABEL_BUILD_RUN, "")
    if not re.fullmatch(r"[0-9]+-[0-9]+", build_run):
        raise PromoteError(f"{ref}: its {LABEL_BUILD_RUN} label is {build_run!r}, not <run id>-<attempt>")
    return f"-r{build_run}"


def written(ref, digest, run=docker):
    """The digest ref names after it was pushed.

    GHCR can answer "not found", or with the tag's former digest, for a moment
    after it took a push (run 52216986772): only the last answer counts."""
    for pause in (*READ_BACK, None):
        try:
            got, error = digest_of(ref, run), None
        except PromoteError as e:
            got, error = None, e
        if got == digest:
            return got
        if pause is not None:
            time.sleep(pause)
    if error:
        raise error
    return got


def copy(image, candidate, digest, run=docker):
    """Copy candidate@digest to image@digest, untagged; returns the report's lines."""
    ref = f"{image}@{digest}"
    rc, _, err = run("create", "-t", ref, f"{candidate}@{digest}")
    if rc != 0:
        raise PromoteError(f"imagetools create failed: {err.strip()}")
    got = written(ref, digest, run)
    if got != digest:
        raise PromoteError(f"{ref} is {got} after the copy")
    return [f"copied `{ref}`, not tagged yet"]


def plan(tags, sha7, digest, suffix, lookup):
    """(tags to set, [(immutable tag kept, the digest it names)]).

    suffix() is the build's run suffix, lookup(tag) the digest a tag names or None."""
    to_set, kept = [], []
    for t in tags:
        if not t.endswith(f"-{sha7}"):
            to_set.append(t)
            continue
        current = lookup(t)
        if current in (None, digest):
            to_set.append(t)
            continue
        kept.append((t, current))
        own = t + suffix()
        current = lookup(own)
        if current not in (None, digest):
            raise PromoteError(f"{own} already names {current}, not {digest}: an immutable tag never moves")
        to_set.append(own)
    return to_set, kept


def promote(image, candidate, digest, sha, tags, run=docker):
    """Tag candidate@digest; returns the report's lines."""
    ref, sha7 = f"{candidate}@{digest}", sha[:7]
    to_set, kept = plan(tags, sha7, digest,
                        lambda: run_suffix(labels_of(ref, run), ref),
                        lambda t: digest_of(f"{image}:{t}", run))
    if not any(re.search(rf"-{sha7}(-r[0-9]+-[0-9]+)?$", t) for t in to_set):
        raise PromoteError(f"no immutable -{sha7} tag among {' '.join(tags)}")
    args = [a for t in to_set for a in ("-t", f"{image}:{t}")]
    rc, _, err = run("create", *args, ref)
    if rc != 0:
        raise PromoteError(f"imagetools create failed: {err.strip()}")
    # The copy must be byte-identical: the published digest is the tested one.
    for t in to_set:
        got = written(f"{image}:{t}", digest, run)
        if got != digest:
            raise PromoteError(f"{image}:{t} is {got}, tested {digest}")
    return ([f"kept immutable pin `{t}` ({d})" for t, d in kept]
            + [f"promoted `{image}@{digest}`:"] + [f"- `{t}`" for t in to_set])


def pinned(image, digest, tag, run=docker):
    """The immutable tag of a published digest, or None."""
    ref = f"{image}@{digest}"
    labels = labels_of(ref, run)
    revision = labels.get(LABEL_REVISION, "")
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise PromoteError(f"{ref}: its {LABEL_REVISION} label is {revision!r}, not a commit")
    first = f"{tag}-{revision[:7]}"
    if digest_of(f"{image}:{first}", run) == digest:
        return first
    own = first + run_suffix(labels, ref)
    return own if digest_of(f"{image}:{own}", run) == digest else None


def main(argv=None, run=docker):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("copy", help="copy a tested candidate digest, untagged")
    p = sub.add_parser("promote", help="tag a tested candidate digest")
    for s in (c, p):
        s.add_argument("--candidate", required=True)
    p.add_argument("--sha", required=True, help="the commit that built it")
    p.add_argument("tags", nargs="+")
    q = sub.add_parser("pinned", help="print a published digest's immutable tag")
    q.add_argument("tag")
    for s in (c, p, q):
        s.add_argument("--image", required=True)
        s.add_argument("--digest", required=True)
    a = ap.parse_args(argv)
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", a.digest):
        ap.error(f"--digest takes sha256:<64 hex>, not {a.digest!r}")
    if a.cmd == "promote" and not re.fullmatch(r"[0-9a-f]{40}", a.sha):
        ap.error(f"--sha takes a full commit, not {a.sha!r}")
    try:
        if a.cmd == "pinned":
            tag = pinned(a.image, a.digest, a.tag, run)
            if tag is None:
                print(f"no immutable tag names {a.image}@{a.digest}", file=sys.stderr)
                return NO_PIN
            print(tag)
            return 0
        if a.cmd == "copy":
            lines = copy(a.image, a.candidate, a.digest, run)
        else:
            lines = promote(a.image, a.candidate, a.digest, a.sha, a.tags, run)
        report = "\n".join(lines) + "\n"
    except PromoteError as e:
        print(f"::error::{e}", file=sys.stderr)
        return 2
    print(report, end="")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
