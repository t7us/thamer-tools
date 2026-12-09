#!/usr/bin/env python3
"""secretscan - find leaked secrets (API keys, tokens, private keys) in any codebase.

Language-agnostic: scans every text file, so it works for Python, JS, Go, Rust, etc.
Usage: python secretscan.py [path] [--json] [--fail]
"""
import argparse, json, math, os, re, sys

PATTERNS = {
    "AWS Access Key": r"AKIA[0-9A-Z]{16}",
    "GitHub Token": r"gh[pousr]_[A-Za-z0-9]{36,}",
    "Google API Key": r"AIza[0-9A-Za-z_\-]{35}",
    "Slack Token": r"xox[baprs]-[0-9A-Za-z\-]{10,}",
    "Telegram Bot Token": r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b",
    "Discord Bot Token": r"[MNO][A-Za-z0-9_-]{23,25}\.[A-Za-z0-9_-]{6}\.[A-Za-z0-9_-]{27,}",
    "Private Key": r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----",
    "Anthropic/OpenAI Key": r"\bsk-[A-Za-z0-9_\-]{32,}",
    "Generic Secret Assignment": r"(?i)\b(?:password|passwd|secret|api[_-]?key|token)\b\s*[:=]\s*['\"][^'\"\s]{8,}['\"]",
}
SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "__pycache__", "target", "dist", "build"}
MAX_SIZE = 1_000_000


def entropy(s):
    if not s:
        return 0.0
    return -sum((s.count(c) / len(s)) * math.log2(s.count(c) / len(s)) for c in set(s))


def scan_file(path):
    findings = []
    try:
        with open(path, "r", encoding="utf-8", errors="strict") as f:
            for no, line in enumerate(f, 1):
                for name, pat in PATTERNS.items():
                    m = re.search(pat, line)
                    if not m:
                        continue
                    if name == "Generic Secret Assignment":
                        val = re.search(r"['\"]([^'\"]+)['\"]", m.group(0)).group(1)
                        if entropy(val) < 3.0:
                            continue
                    findings.append({"file": path, "line": no, "type": name,
                                     "match": m.group(0)[:6] + "..."})
    except (UnicodeDecodeError, OSError):
        pass
    return findings


def walk(root):
    if os.path.isfile(root):
        yield root
        return
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for fn in files:
            p = os.path.join(d, fn)
            if os.path.getsize(p) <= MAX_SIZE:
                yield p


def main():
    ap = argparse.ArgumentParser(description="Scan for leaked secrets.")
    ap.add_argument("path", nargs="?", default=".")
    ap.add_argument("--json", action="store_true", help="JSON output")
    ap.add_argument("--fail", action="store_true", help="exit 1 if secrets found (for CI)")
    a = ap.parse_args()
    results = [f for p in walk(a.path) for f in scan_file(p)]
    if a.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        for r in results:
            print(f"[!] {r['type']}: {r['file']}:{r['line']}  ({r['match']})")
        print(f"\n{len(results)} potential secret(s) found.")
    sys.exit(1 if (a.fail and results) else 0)


if __name__ == "__main__":
    main()
