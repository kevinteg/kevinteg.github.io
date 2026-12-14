#!/usr/bin/python3
"""Tests for check_site.py, on made-up hosts and names. Run: /usr/bin/python3 tools/test_check_site.py

check_site.py reads this file too, so each made-up leak is written in two pieces."""
import sys
import tempfile
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
