#!/usr/bin/env python3
"""Check (or, with --fix, write) the Content-Security-Policy meta tag of every page in site/.

GitHub Pages can't send our own HTTP headers, so each page carries its policy in
<meta http-equiv="Content-Security-Policy">. The policy below is the same for every page,
except for script-src: it lists the sha256 hash of each inline <script> on that page.
Editing an inline script changes its hash, and the browser then refuses to run it.
Run `tools/check_csp.py --fix` after such an edit. The deploy workflow runs the check.

It also fails when a page loads a script from another origin: scripts are served from site/.
"""

import base64
import hashlib
import re
import sys
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "site"

GOATCOUNTER = "https://brewberrypi.goatcounter.com"

# script-src gets "'self'" plus the page's inline-script hashes.
POLICY = [
    ("default-src", "'none'"),
    ("script-src", None),
    ("style-src", "'self'"),
    ("img-src", f"'self' {GOATCOUNTER}"),
    ("font-src", "'self'"),
    ("connect-src", f"'self' {GOATCOUNTER}"),
    ("manifest-src", "'self'"),
    ("base-uri", "'none'"),
    ("form-action", "'none'"),
    ("object-src", "'none'"),
    ("upgrade-insecure-requests", ""),
]

SCRIPT_RE = re.compile(r"<script\b([^>]*)>(.*?)</script>", re.S | re.I)
SRC_RE = re.compile(r"""\bsrc\s*=\s*["']([^"']*)["']""", re.I)
DATA_BLOCK_RE = re.compile(r"""\btype\s*=\s*["']application/(ld\+)?json["']""", re.I)
META_RE = re.compile(
    r"""(<meta http-equiv="Content-Security-Policy" content=")([^"]*)(">)""", re.I
)


def sha256(text: str) -> str:
    return "'sha256-" + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode() + "'"


def expected_policy(html: str) -> str:
    hashes = []
    for attrs, body in SCRIPT_RE.findall(html):
        if SRC_RE.search(attrs) or DATA_BLOCK_RE.search(attrs):
            continue
        h = sha256(body)
        if h not in hashes:
            hashes.append(h)
    parts = []
    for name, value in POLICY:
        if value is None:
            value = " ".join(["'self'", *hashes])
        parts.append(f"{name} {value}".strip())
    return "; ".join(parts)


def external_scripts(html: str) -> list[str]:
    srcs = [m.group(1) for attrs, _ in SCRIPT_RE.findall(html) if (m := SRC_RE.search(attrs))]
    return [s for s in srcs if s.startswith("//") or re.match(r"^[a-z][a-z0-9+.-]*:", s, re.I)]


def main() -> int:
    fix = "--fix" in sys.argv[1:]
    errors = []
    for page in sorted(SITE.glob("*.html")):
        html = page.read_text(encoding="utf-8")
        name = page.name
        for src in external_scripts(html):
            errors.append(f"{name}: script from another origin: {src}")
        meta = META_RE.search(html)
        if not meta:
            errors.append(f'{name}: no <meta http-equiv="Content-Security-Policy" content="...">')
            continue
        want = expected_policy(html)
        if meta.group(2) == want:
            continue
        if fix:
            page.write_text(html[: meta.start(2)] + want + html[meta.end(2) :], encoding="utf-8")
            print(f"{name}: CSP updated")
        else:
            errors.append(f"{name}: CSP out of date (run tools/check_csp.py --fix)\n  have: {meta.group(2)}\n  want: {want}")
    for e in errors:
        print(e, file=sys.stderr)
    if not errors:
        print("CSP ok")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
