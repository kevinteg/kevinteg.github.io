#!/usr/bin/python3
"""Tests for check_site.py, on made-up hosts and names. Run: /usr/bin/python3 tools/test_check_site.py

check_site.py reads this file too, so each made-up leak is written in two pieces."""
import os
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_site as c


SHED = "shed." + c.PUBLIC_EMAIL.split("@")[1]
OTHER = "b@" + "example.org"


def lists(folder, roster="  domain: attic.example.org\n  domain: %s\n" % SHED,
          people='"%s": "kevin",\n"%s": "zebedee"\n' % (c.PUBLIC_EMAIL, OTHER)):
    for name in (c.ROSTER, c.PEOPLE):
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
    (folder / c.ROSTER).write_text(roster)
    (folder / c.PEOPLE).write_text(people)
    return folder


class Leaks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.rules = c.RULES + c.private_rules(lists(Path(tmp.name)))

    def test_private_text_is_found(self):
        for text in ("see attic.example.org", "example.org", "https://%s/x" % SHED,
                     "Zebedee wrote it", OTHER, "10.1.2." + "3", "at 192.168.1." + "20",
                     "nas." + "lan", "206-555-" + "0100", "(206) 555-" + "0100",
                     "1234 NE Maple " + "Street", "12 45th " + "Ave", "1HGCM82633A" + "004352"):
            self.assertTrue(c.leaks("f", text, self.rules), text)

    def test_public_text_is_not(self):
        for text in ("kevin@tegtmeier.me", "Kevin Tegtmeier", "tegtmeier.me", "2012 - 2020",
                     "version 3.1.9", "over 10,000 hosts", "family=Inter:wght@400;600;700"):
            self.assertEqual(c.leaks("f", text, self.rules), [], text)

    def test_a_finding_never_prints_the_text(self):
        self.assertNotIn("zebedee", c.leaks("f", "Zebedee", self.rules)[0].lower())

    def test_empty_lists_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            c.private_rules(lists(Path(tmp), roster="sites: []\n"))


class Output(unittest.TestCase):
    def setUp(self):
        # the made-up resume.pdf is no PDF, so pdftotext is not asked to read it
        patch = mock.patch.object(c, "run", return_value="")
        patch.start()
        self.addCleanup(patch.stop)

    def site(self, body):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        site = Path(tmp.name)
        for p in c.PAGES:
            (site / p).parent.mkdir(parents=True, exist_ok=True)
            (site / p).write_text("<title>t</title>" + (body if p == "index.html" else ""))
        return site

    def test_whole(self):
        self.assertEqual(c.output(self.site('<a href="/resume/">r</a><a href="https://x.test/no">x</a><a href="#a">a</a>')), [])

    def test_dead_link_and_missing_page(self):
        site = self.site('<a href="/gone/">g</a>')
        (site / "resume/resume.pdf").unlink()
        self.assertEqual(len(c.output(site)), 2)

    def test_public_stops_a_foreign_address_and_never_names_it(self):
        for body in ('<a href="https://attic.test/x">x</a>', '<img src="//attic.test/x.png">',
                     "see HTTP://attic.test", "https&#58;//attic.test", '<a href="http://shelf/x">x</a>',
                     '<a href="https://kevinteg.github.io:1' + '@attic.test/">x</a>'):
            found = c.public(self.site(body))
            self.assertTrue(any("not in HOSTS" in f for f in found), (body, found))
            self.assertFalse(any("attic" in f or "shelf" in f for f in found), found)

    def test_public_stops_generic_private_text(self):
        for body in ("/Users" + "/someone/x", "10.1.2." + "3", "secrets/a.sops" + ".yaml", "age1" + "q" * 58):
            self.assertEqual(len(c.public(self.site(body))), 1, body)

    def test_public_passes_an_allowed_site_and_refuses_an_unknown_file(self):
        site = self.site('<link href="https://fonts.googleapis.com/css2">kevin@tegtmeier.me')
        self.assertEqual(c.public(site), [])
        (site / "notes.docx").write_bytes(b"x")
        self.assertEqual(len(c.public(site)), 1)

    def test_a_deflated_pdf_link_is_read(self):
        z = zlib.compress(b"<</S/URI/URI (https://attic.test/x)>>")
        self.assertIn("attic.test", c.pdf_links(b"1 0 obj\nstream\n" + z + b"\nendstream"))


class Push(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        patch = mock.patch.object(c, "ROOT", self.repo)
        patch.start()
        self.addCleanup(patch.stop)
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        clean = mock.patch.dict(os.environ, env, clear=True)
        clean.start()
        self.addCleanup(clean.stop)
        c.run("git", "init", "-q")
        c.run("git", "config", "user.name", "Kevin")
        c.run("git", "config", "user.email", c.PUBLIC_EMAIL)
        c.run("git", "config", "commit.gpgsign", "false")

    def commit(self, name, text, message="note"):
        (self.repo / name).write_text(text)
        c.run("git", "add", "-A")
        c.run("git", "commit", "-q", "-m", message)
        return c.run("git", "rev-parse", "HEAD").strip()

    def found(self, sha):
        return c.pushed(["refs/heads/main %s refs/heads/main %s" % (sha, "0" * 40)], c.RULES)

    def test_a_clean_push_passes_and_a_deletion_is_not_read(self):
        sha = self.commit("a.md", "hello", "note\n\nCo-Authored-By: Claude <%s>" % c.BOT_EMAILS[0])
        self.assertEqual(self.found(sha), [])
        self.assertEqual(self.found("0" * 40), [])

    def test_private_text_in_an_earlier_commit_is_found(self):
        self.commit("a.md", "at 10.1.2." + "3")
        self.assertEqual(len(self.found(self.commit("a.md", "gone"))), 1)

    def test_a_message_and_an_unknown_file_are_found(self):
        self.assertEqual(len(self.found(self.commit("a.md", "x", "from 10.1.2." + "3"))), 1)
        self.assertEqual(len(self.found(self.commit("b.zip", "x"))), 2)

    def test_the_hook_must_be_the_repos_own_plain_file(self):
        source, hook = self.repo / "s", self.repo / "h"
        source.write_text("x")
        self.assertIn("not installed", c.hook_state(source, hook))
        hook.symlink_to(source)
        self.assertIn("regular", c.hook_state(source, hook))
        hook.unlink()
        hook.write_text("x")
        self.assertIn("cannot run", c.hook_state(source, hook))
        hook.chmod(0o755)
        self.assertIsNone(c.hook_state(source, hook))
        hook.write_text("y")
        self.assertIn("out of date", c.hook_state(source, hook))


if __name__ == "__main__":
    unittest.main()
