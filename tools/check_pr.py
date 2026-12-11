#!/usr/bin/env python3
"""What a pull request to the index may touch, and which packages 'validate' must verify.

Run from main's copy of this file (never the PR's) with the PR's checkout as the current
directory:

    python check_pr.py <base sha> <author login>

prints one owner/name per changed package entry, for 'tiko publish --verify'. Exits 1, with
the reasons on stderr, when the PR touches anything but packages/<owner>/<name>.toml and
owners/<owner>.toml -- unless the PR is the index maintainer's -- or when an owner file
it adds is not the author's own.
"""
import re
import subprocess
import sys
import tomllib

MAINTAINER = "paulsquires"
ENTRY = re.compile(r"^packages/([a-z][a-z0-9_-]*)/([a-z][a-z0-9_]*)\.toml$")
OWNER = re.compile(r"^owners/([a-z][a-z0-9_-]*)\.toml$")


def changed(base):
    out = subprocess.run(["git", "diff", "--name-status", "--no-renames", base, "HEAD"],
                         check=True, capture_output=True, text=True).stdout
    for line in out.splitlines():
        status, path = line.split("\t", 1)
        yield status, path


def main():
    sys.stdout.reconfigure(newline="\n")   # LF on Windows too: the workflow reads it with bash
    base, author = sys.argv[1], sys.argv[2].lower()
    errors, verify = [], []
    for status, path in changed(base):
        m = ENTRY.match(path)
        if m:
            if status == "D":
                errors.append(f"{path}: a package entry is never deleted (yank its versions)")
            else:
                verify.append(f"{m.group(1)}/{m.group(2)}")
            continue
        m = OWNER.match(path)
        if m:
            if status == "D":
                errors.append(f"{path}: an owner file is never deleted")
            elif status == "A" and author != MAINTAINER:
                with open(path, "rb") as f:
                    doc = tomllib.load(f)
                if doc.get("kind") != "user" or str(doc.get("login", "")).lower() != m.group(1) \
                        or m.group(1) != author or not isinstance(doc.get("github-id"), int):
                    errors.append(f"{path}: a new owner file is the author's own: kind = \"user\", "
                                  f"login = \"{author}\", github-id = <your numeric id>")
            continue
        if author != MAINTAINER:
            errors.append(f"{path}: outside packages/ and owners/ (only the index maintainer changes it)")
    for e in errors:
        print("check_pr: " + e, file=sys.stderr)
    for v in sorted(set(verify)):
        print(v)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
