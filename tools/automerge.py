#!/usr/bin/env python3
"""Whether a pull request that passed 'validate' merges itself.

    python automerge.py <pr files json> <author id>

with the PR's files as 'gh api repos/<repo>/pulls/<n>/files' gives them, run in a checkout
of main. Prints "merge" or "review: <why>".

A PR merges itself only when it is a NEW VERSION OF A PACKAGE THAT EXISTS: every file a
modified packages/<owner>/<name>.toml, and the author the owner, or one of its maintainers,
in owners/<owner>.toml as main has it. A new package, a new owner, a change to an owner
file or to anything else waits for the maintainer's review.
"""
import json
import os
import re
import sys
import tomllib

ENTRY = re.compile(r"^packages/([a-z][a-z0-9_-]*)/([a-z][a-z0-9_]*)\.toml$")


def decide(files, author_id):
    if not files:
        return "review: the PR changes nothing"
    for f in files:
        name, status = f["filename"], f["status"]
        m = ENTRY.match(name)
        if not m:
            return f"review: {name} is not a package entry"
        if status != "modified" or not os.path.isfile(name):
            return f"review: {name} is a new package"
        owner_file = f"owners/{m.group(1)}.toml"
        if not os.path.isfile(owner_file):
            return f"review: {owner_file} is not on main"
        with open(owner_file, "rb") as fh:
            owner = tomllib.load(fh)
        ids = {str(owner.get("github-id", ""))} | {str(x) for x in owner.get("maintainers", [])}
        if str(author_id) not in ids:
            return f"review: the author is not {m.group(1)} or one of its maintainers"
    return "merge"


def main():
    with open(sys.argv[1], encoding="utf-8") as f:
        files = json.load(f)
    print(decide(files, sys.argv[2]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
