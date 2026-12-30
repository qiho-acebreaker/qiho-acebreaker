import re
import unittest
import xml.etree.ElementTree as ET
from unittest import mock

import github_cards
import langs_card
import stats_card
from github_cards import combine
from test_stats_card import CARD

NS = "{http://www.w3.org/2000/svg}"
LANGS = [{"name": "C++", "color": "#f34b7d", "pct": 60.0}, {"name": "Java", "color": "#b07219", "pct": 40.0}]


class CombineTest(unittest.TestCase):
    def setUp(self):
        self.svg = combine(stats_card.render(stats_card.parse(CARD)), langs_card.render(LANGS))
        self.root = ET.fromstring(self.svg)

    def test_both_cards_side_by_side_at_the_same_height(self):
        self.assertEqual((self.root.get("width"), self.root.get("height")), ("899", "195"))
        self.assertEqual(self.root.get("viewBox"), "0 0 899 195")
        cards = self.root.findall(f"{NS}svg")
        self.assertEqual([(c.get("x"), c.get("width")) for c in cards], [("0", "467"), ("479", "420")])

    def test_ids_are_unique_and_every_reference_resolves(self):
        ids = [e.get("id") for e in self.root.iter() if e.get("id")]
        self.assertEqual(len(ids), len(set(ids)))
        refs = set(re.findall(r"url\(#([\w-]+)\)", self.svg)) | set(re.findall(r'aria-labelledby="([\w-]+)"', self.svg))
        self.assertTrue(refs)
        self.assertLessEqual(refs, set(ids))

    def test_title_names_both_cards_and_animations_survive(self):
        title = self.root.find(f"{NS}title").text
        self.assertIn("what am i doing in my life?", title)
        self.assertIn("Most used languages: C++ 60.0%, Java 40.0%", title)
        self.assertIn("@keyframes sweep", self.svg)
        self.assertIn("@keyframes fill", self.svg)

    def test_empty_language_list_still_combines(self):
        ET.fromstring(combine(stats_card.render(stats_card.parse(CARD)), langs_card.render([])))


class FetchLangsTest(unittest.TestCase):
    def test_aggregates_across_repos_including_forks(self):
        repos = [
            {"full_name": "me/a", "fork": False, "size": 10},
            {"full_name": "me/b", "fork": False, "size": 20},
            {"full_name": "me/mirror", "fork": True, "size": 30},
            {"full_name": "me/empty", "fork": False, "size": 0},
        ]
        langs = {
            "/users/me/repos?per_page=100&type=owner&sort=pushed&page=1": repos,
            "/repos/me/a/languages": {"Python": 60, "C": 40},
            "/repos/me/b/languages": {"Python": 40, "Rust": 60},
            "/repos/me/mirror/languages": {"Rust": 100},
        }
        with mock.patch.object(github_cards, "gh_get", side_effect=lambda path: langs[path]) as get:
            result = github_cards.fetch_top_langs("me")
        self.assertEqual([l["name"] for l in result], ["Rust", "Python", "C"])
        self.assertEqual([l["pct"] for l in result], [53.3, 33.3, 13.3])
        self.assertIn("/repos/me/mirror/languages", [c.args[0] for c in get.call_args_list])
        self.assertNotIn("/repos/me/empty/languages", [c.args[0] for c in get.call_args_list])


if __name__ == "__main__":
    unittest.main()
