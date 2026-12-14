#!/usr/bin/python3
"""check_site.py: is the built site whole, and does this public repo hold anything private?

    make check        builds _site/ from nothing, then runs this

Output: the pages are there and not empty, each has a title, and every link or file a
page names inside the site exists.

Leaks: the files git would publish, the built pages and the text of the resume PDF are
read for an address, a phone number, a private network address, a vehicle number, an
email other than the public one, and the household's own names and hosts. This repo is
public, so those names and hosts are NOT written here: they are read at run time from
the two private checkouts beside it. Without them the check fails, because a leak
check with nothing to look for passes everything. A finding names the place and the
rule, never the text.

Standard library and, for the PDF, pdftotext. Exit 0 on pass.
"""
import os
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "_site"
PRIVATE = Path(os.environ.get("PRIVATE_LISTS", ROOT.parent))
ROSTER = "sites-hq/sites.yaml"
PEOPLE = "site-common/shared/mkdocs/glass-principals.js"
PAGES = ("index.html", "resume/index.html", "resume/resume.pdf", "writing/index.html",
         "css/main.css", "favicon.png")
PUBLIC_NAME = "kevin"
PUBLIC_EMAIL = "kevin@tegtmeier.me"
TEXT = {".md", ".html", ".css", ".typ", ".py", ".yml", ".yaml", ".js", ".json", ".txt", ".xml", ""}

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
RULES = [
    ("a private network address", re.compile(
        r"(?<![\d.])(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?![\d.])")),
    ("a local host name", re.compile(r"\b[a-z0-9-]+\.(?:lan|local|internal|home\.arpa)\b", re.I)),
    ("a phone number", re.compile(r"(?<![\d.-])(?:\+?1[-. ])?\(?\d{3}\)?[-. ]\d{3}[-. ]\d{4}(?![\d.-])")),
    ("a street address", re.compile(
        r"\b\d{2,6} (?:(?:N|S|E|W|NE|NW|SE|SW)\.? )?(?:[A-Z][a-z]+ |\d+(?:st|nd|rd|th) ){1,3}"
        r"(?:St|Street|Ave|Avenue|Rd|Road|Dr|Drive|Ln|Lane|Ct|Court|Pl|Place|Way|Blvd|Boulevard)\b")),
    ("a vehicle number", re.compile(r"\b(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-HJ-NPR-Z0-9]{17}\b")),
]


def private_rules(where=PRIVATE):
    """The household's hosts and names as rules, from the two lists in `where`."""
    roster = (where / ROSTER).read_text(encoding="utf-8")
    people = (where / PEOPLE).read_text(encoding="utf-8")
    hosts = set(re.findall(r"(?m)^\s*domain:\s*([a-z0-9.-]+)", roster))
    names = set(re.findall(r'"[^"@\s]+@[^"\s]+":\s*"([a-z]+)"', people)) - {PUBLIC_NAME, "household"}
    if not hosts or not names:
        raise ValueError("no hosts or no names were found in it")
    public_zone = PUBLIC_EMAIL.split("@")[1]
    out = []
    for zone in sorted({".".join(h.split(".")[-2:]) for h in hosts}):
        # the public zone's bare name may stand; a host under it may not
        head = r"[a-z0-9-]+\." if zone == public_zone else r"(?:[a-z0-9-]+\.)*"
        out.append(("a household host", re.compile(r"(?<![\w.@-])" + head + re.escape(zone) + r"\b", re.I)))
    out.append(("a household name", re.compile(r"\b(?:%s)\b" % "|".join(sorted(names)), re.I)))
    return out


def leaks(name, text, rules):
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        found = [why for why, rx in rules if rx.search(line)]
        if any(m.lower() != PUBLIC_EMAIL for m in EMAIL.findall(line)):
            found.append("an email address that is not the public one")
        out += ["%s:%d: %s" % (name, n, why) for why in dict.fromkeys(found)]
    return out


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.title, self.in_title = [], "", False

    def handle_starttag(self, tag, attrs):
        self.in_title = tag == "title"
        self.links += [v for k, v in attrs if k in ("href", "src") and v]

    def handle_endtag(self, tag):
        self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data


def output(site):
    """What is missing from the built site, one line each."""
    out = ["%s: not built, or empty" % p for p in PAGES
           if not (site / p).is_file() or not (site / p).stat().st_size]
    for page in sorted(site.rglob("*.html")):
        rel = page.relative_to(site).as_posix()
        p = Page()
        p.feed(page.read_text(encoding="utf-8"))
        if not p.title.strip():
            out.append("%s: no title" % rel)
        for link in p.links:
            parts = urlsplit(link)
            if parts.scheme or parts.netloc or not parts.path:
                continue
            path = unquote(parts.path)
            target = site / path.lstrip("/") if path.startswith("/") else page.parent / path
            if not (target / "index.html" if target.is_dir() else target).is_file():
                out.append("%s: a dead link to %s" % (rel, link))
    return out


def run(*cmd):
    return subprocess.run(cmd, cwd=str(ROOT), check=True, stdout=subprocess.PIPE).stdout.decode("utf-8")


def published_texts():
    """(name, text) of every text file git holds or would add, the built pages, the PDF."""
    for rel in run("git", "ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0"):
        path = ROOT / rel
        if rel and path.is_file() and path.suffix.lower() in TEXT:
            yield rel, path.read_text(encoding="utf-8", errors="replace")
    for path in sorted(SITE.rglob("*.html")):
        yield "_site/" + path.relative_to(SITE).as_posix(), path.read_text(encoding="utf-8")
    yield "_site/resume/resume.pdf", run("pdftotext", "-layout", str(SITE / "resume/resume.pdf"), "-")


def main():
    found = output(SITE)
    try:
        rules = RULES + private_rules()
    except (OSError, ValueError) as e:
        found.append("the private lists in %s cannot be read (%s): the leak check cannot run"
                     % (PRIVATE.name, e.__class__.__name__))
    else:
        if not found:
            for name, text in published_texts():
                found += leaks(name, text, rules)
    for line in found:
        print("check: " + line)
    print("check: FAIL, %d finding(s)" % len(found) if found else "check: the site is whole and nothing private is in it")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
