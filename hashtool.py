#!/usr/bin/env python3
"""hashtool - hash files, verify checksums, and detect changes in a folder.

Usage:
  python hashtool.py hash FILE [-a sha256]
  python hashtool.py verify FILE EXPECTED_HASH [-a sha256]
  python hashtool.py snapshot DIR -o manifest.json
  python hashtool.py diff DIR manifest.json
"""
import argparse, hashlib, json, os, sys


def file_hash(path, algo="sha256"):
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def snapshot(root, algo="sha256"):
    out = {}
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x != ".git"]
        for fn in files:
            p = os.path.join(d, fn)
            out[os.path.relpath(p, root)] = file_hash(p, algo)
    return out


def main():
    ap = argparse.ArgumentParser(description="File integrity tool.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("hash", "verify"):
        s = sub.add_parser(name); s.add_argument("file")
        if name == "verify":
            s.add_argument("expected")
        s.add_argument("-a", "--algo", default="sha256")
    s = sub.add_parser("snapshot"); s.add_argument("dir"); s.add_argument("-o", "--out", default="manifest.json")
    s = sub.add_parser("diff"); s.add_argument("dir"); s.add_argument("manifest")
    a = ap.parse_args()

    if a.cmd == "hash":
        print(f"{file_hash(a.file, a.algo)}  {a.file}")
    elif a.cmd == "verify":
        ok = file_hash(a.file, a.algo).lower() == a.expected.lower()
        print("OK - hash matches" if ok else "MISMATCH - file differs!")
        sys.exit(0 if ok else 1)
    elif a.cmd == "snapshot":
        data = snapshot(a.dir)
        with open(a.out, "w") as f:
            json.dump(data, f, indent=2)
        print(f"Saved {len(data)} file hashes to {a.out}")
    elif a.cmd == "diff":
        old = json.load(open(a.manifest)); new = snapshot(a.dir)
        added = sorted(set(new) - set(old)); removed = sorted(set(old) - set(new))
        changed = sorted(k for k in set(old) & set(new) if old[k] != new[k])
        for k in added: print(f"+ added    {k}")
        for k in removed: print(f"- removed  {k}")
        for k in changed: print(f"~ modified {k}")
        print(f"{len(added)} added, {len(removed)} removed, {len(changed)} modified.")
        sys.exit(1 if (added or removed or changed) else 0)


if __name__ == "__main__":
    main()
