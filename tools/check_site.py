#!/usr/bin/python3
"""check_site.py: is the built site whole, and does this public repo hold anything private?

    make check                  builds _site/ from nothing, then runs this
    check_site.py --push        the pre-push hook: every commit the push would publish
    check_site.py --public      GitHub's build, before the deploy: _site/ alone

Output: the pages are there and not empty, each has a title, and every link or file a
page names inside the site exists.

Leaks: the files git would publish, the built pages and the text of the resume PDF are
read for an address, a phone number, a private network address, a vehicle number, an
email other than the public one, and the household's own names and hosts. This repo is
public, so those names and hosts are NOT written here: they are read at run time from
the two private checkouts beside it. Without them the check fails, because a leak
check with nothing to look for passes everything. A finding names the place and the
rule, never the text.

--public needs no private list, so it names none: an address on the web outside HOSTS,
and every generic rule below, stops the deploy. It says where, and never what, since the
log of a public repo is public.

Standard library and, for the PDF, pdftotext. Exit 0 on pass.
"""
import os
import re
import stat
import subprocess
import sys
import zlib
from html import unescape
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

IMAGE = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".webp"}
# The hosts a page may link or load from. A new one is added here on purpose.
HOSTS = {"fonts.googleapis.com", "kevinteg.github.io"}
WEB = re.compile(r"(?:\b(?:https?|wss?|ftp):)?//[^\s\"'<>()\\]+", re.I)
BOT_EMAILS = ["noreply@" + host for host in ("anthropic.com", "github.com")]

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
RULES = [
    ("a private network address", re.compile(
        r"(?<![\d.])(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?![\d.])")),
    ("a local host name", re.compile(r"\b[a-z0-9-]+\.(?:lan|local|internal|home\.arpa)\b", re.I)),
    ("a phone number", re.compile(r"(?<![\d.-])(?:\+?1[-. ])?\(?\d{3}\)?[-. ]\d{3}[-. ]\d{4}(?![\d.-])")),
    ("a street address", re.compile(
        r"\b\d{2,6} (?:(?:N|S|E|W|NE|NW|SE|SW)\.? )?(?:[A-Z][a-z]+ |\d+(?:st|nd|rd|th) ){1,3}"
        r"(?:St|Street|Ave|Avenue|Rd|Road|Dr|Drive|Ln|Lane|Ct|Court|Pl|Place|Way|Blvd|Boulevard)\b")),
    ("a path on the owner's Mac", re.compile(r"/Users/[A-Za-z]")),
    ("an encrypted-secrets file", re.compile(r"\.sops\.[a-z]", re.I)),
    ("an age key", re.compile(r"\bage1[0-9a-z]{20,}|AGE-SECRET-[K]EY-1", re.I)),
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


def foreign(name, text):
    """A finding for each line that names a web address outside HOSTS; never the address."""
    out = []
    for n, line in enumerate(unescape(text).splitlines(), 1):
        for url in WEB.findall(line):
            try:
                host = urlsplit(url).hostname
            except ValueError:
                host = None
            if host not in HOSTS and (host is None or "." in host or ":" in url[:6]):
                out.append("%s:%d: a web address whose host is not in HOSTS" % (name, n))
                break
    return out


def pdf_links(data):
    """The link targets inside a PDF, from its plain and its deflated streams."""
    parts = [data]
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        try:
            parts.append(zlib.decompressobj().decompress(m.group(1)))
        except zlib.error:
            pass
    return "\n".join(u.decode("latin-1") for p in parts for u in re.findall(rb"/URI\s*\((.*?)\)", p, re.S))


def public(site):
    """What must not be deployed, found with no private list."""
    found = output(site)
    for path in sorted(p for p in site.rglob("*") if p.is_file()):
        rel = "_site/" + path.relative_to(site).as_posix()
        if path.suffix.lower() in TEXT:
            text = path.read_text(encoding="utf-8", errors="replace")
        elif path.suffix.lower() == ".pdf":
            text = run("pdftotext", "-layout", str(path), "-") + "\n" + pdf_links(path.read_bytes())
        elif path.suffix.lower() in IMAGE:
            continue
        else:
            found.append("%s: a file type this check cannot read" % rel)
            continue
        found += leaks(rel, text, RULES) + foreign(rel, text)
    return found


def pushed(refs, rules):
    """Findings in every commit the refs (git's pre-push lines) would publish, its message,
    its author and each file it changes; a commit already on a remote is not read again."""
    found, seen = [], set()
    for line in refs:
        _, sha, _, _ = line.split()
        if not sha.strip("0"):
            continue  # a deletion publishes nothing
        if run("git", "cat-file", "-t", sha).strip() == "tag":
            found += leaks("tag %s" % sha[:9], drop_bots(run("git", "cat-file", "tag", sha)), rules)
        for c in run("git", "rev-list", sha, "--not", "--remotes").split():
            if c in seen:
                continue
            seen.add(c)
            found += leaks("commit %s, its message" % c[:9],
                           drop_bots(run("git", "show", "-s", "--format=%an %ae%n%cn %ce%n%B", c)), rules)
            names = run("git", "diff-tree", "-r", "-m", "--root", "--no-commit-id", "--name-only",
                        "--diff-filter=d", "-z", c).split("\0")
            for rel in sorted({n for n in names if n}):
                where, kind = "%s %s" % (c[:9], rel), Path(rel).suffix.lower()
                found += leaks(where, rel, rules)
                if kind in TEXT:
                    blob = subprocess.run(["git", "show", "%s:%s" % (c, rel)], cwd=str(ROOT), check=True,
                                          stdout=subprocess.PIPE).stdout
                    found += leaks(where, blob.decode("utf-8", "replace"), rules)
                elif kind not in IMAGE:
                    found.append("%s: a file type this check cannot read" % where)
    return found


def drop_bots(text):
    for email in BOT_EMAILS:
        text = text.replace(email, "")
    return text


def hook_state(source, hook):
    """None when the installed hook is the repo's own, a plain file that can run."""
    try:
        mode = hook.lstat().st_mode
    except OSError:
        return "the pre-push hook is not installed"
    if not stat.S_ISREG(mode):
        return "the pre-push hook is not a regular file"
    if not mode & stat.S_IXUSR:
        return "the pre-push hook cannot run"
    if hook.read_bytes() != source.read_bytes():
        return "the pre-push hook is out of date"
    return None


def report(found, good):
    for line in found:
        print("check: " + line)
    print("check: FAIL, %d finding(s)" % len(found) if found else "check: " + good)
    return 1 if found else 0


def main(args):
    if args == ["--public"]:
        return report(public(SITE), "the site is whole, and every address on it is an allowed one")
    if args == ["--push"]:
        return report(pushed(sys.stdin.read().splitlines(), RULES + private_rules()), "nothing private is in this push")
    if args:
        print("usage: check_site.py [--push | --public]", file=sys.stderr)
        return 2
    found = public(SITE)
    if not os.environ.get("GITHUB_ACTIONS"):
        hook = ROOT / run("git", "rev-parse", "--git-path", "hooks/pre-push").strip()
        state = hook_state(ROOT / "tools/pre-push", hook)
        if state:
            found.append(state + ": run make install-hooks")
    try:
        rules = RULES + private_rules()
    except (OSError, ValueError) as e:
        found.append("the private lists in %s cannot be read (%s): the leak check cannot run"
                     % (PRIVATE.name, e.__class__.__name__))
    else:
        if not found:
            for name, text in published_texts():
                found += leaks(name, text, rules)
    return report(found, "the site is whole and nothing private is in it")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
