#!/usr/bin/env python3
"""codestats - count files and lines of code per language in any project.

Usage: python codestats.py [path] [--json]
"""
import argparse, json, os
from collections import defaultdict

LANGS = {
    ".py": "Python", ".js": "JavaScript", ".mjs": "JavaScript", ".ts": "TypeScript",
    ".go": "Go", ".rs": "Rust", ".c": "C", ".h": "C", ".cpp": "C++", ".java": "Java",
    ".kt": "Kotlin", ".cs": "C#", ".php": "PHP", ".rb": "Ruby", ".sh": "Shell",
    ".html": "HTML", ".css": "CSS", ".lua": "Lua", ".swift": "Swift",
}
COMMENTS = {"Python": "#", "Shell": "#", "Ruby": "#", "Lua": "--"}
SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "__pycache__", "target", "dist", "build"}


def count(path, lang):
    code = blank = comment = 0
    mark = COMMENTS.get(lang, "//")
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            s = line.strip()
            if not s:
                blank += 1
            elif s.startswith(mark):
                comment += 1
            else:
                code += 1
    return code, comment, blank


def main():
    ap = argparse.ArgumentParser(description="Lines of code per language.")
    ap.add_argument("path", nargs="?", default=".")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    stats = defaultdict(lambda: {"files": 0, "code": 0, "comment": 0, "blank": 0})
    for d, dirs, files in os.walk(a.path):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for fn in files:
            lang = LANGS.get(os.path.splitext(fn)[1].lower())
            if lang:
                c, cm, b = count(os.path.join(d, fn), lang)
                s = stats[lang]
                s["files"] += 1; s["code"] += c; s["comment"] += cm; s["blank"] += b
    if a.json:
        print(json.dumps(stats, indent=2))
        return
    print(f"{'Language':<12}{'Files':>7}{'Code':>9}{'Comment':>9}{'Blank':>8}")
    print("-" * 45)
    for lang, s in sorted(stats.items(), key=lambda x: -x[1]["code"]):
        print(f"{lang:<12}{s['files']:>7}{s['code']:>9}{s['comment']:>9}{s['blank']:>8}")


if __name__ == "__main__":
    main()
