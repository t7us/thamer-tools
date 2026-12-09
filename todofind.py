#!/usr/bin/env python3
"""todofind - list TODO / FIXME / HACK / BUG notes across a project, any language.

Usage: python todofind.py [path] [--json]
"""
import argparse, json, os, re

TAGS = re.compile(r"\b(TODO|FIXME|HACK|BUG|XXX)\b[:\s-]*(.*)")
SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "__pycache__", "target", "dist", "build"}


def main():
    ap = argparse.ArgumentParser(description="Find TODO notes.")
    ap.add_argument("path", nargs="?", default=".")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    found = []
    for d, dirs, files in os.walk(a.path):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for fn in files:
            p = os.path.join(d, fn)
            try:
                with open(p, "r", encoding="utf-8") as f:
                    for no, line in enumerate(f, 1):
                        m = TAGS.search(line)
                        if m and any(c in line for c in ("#", "//", "/*", "--", "<!--")):
                            found.append({"file": p, "line": no, "tag": m.group(1), "note": m.group(2).strip()})
            except (UnicodeDecodeError, OSError):
                continue
    if a.json:
        print(json.dumps(found, indent=2, ensure_ascii=False))
    else:
        for r in found:
            print(f"{r['tag']:<6} {r['file']}:{r['line']}  {r['note']}")
        print(f"\n{len(found)} note(s).")


if __name__ == "__main__":
    main()
