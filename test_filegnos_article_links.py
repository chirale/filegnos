"""Check navigation among the bundled encyclopedia entries."""

import re
import unittest
from urllib.parse import urlsplit

from filegnos_tui.library import load_articles


class ArticleLinkTests(unittest.TestCase):
    def test_curated_links_resolve_and_reach_the_whole_catalog(self):
        articles = {a.id: a for a in load_articles() if a.section != "Project"}
        links = {key: set() for key in articles}
        for key, article in articles.items():
            # Missing destinations survive the Markdown rewrite as relative paths.
            for href in re.findall(r"\]\(<?([^\s)>]+)", article.body):
                target = urlsplit(href)
                if target.scheme == "article":
                    self.assertIn(target.path, articles, f"{key} links to {href}")
                    links[key].add(target.path)
                elif target.path:
                    self.assertTrue(target.scheme, f"Unresolved link in {key}: {href}")

        seen = set()
        pending = {"concepts/model"}
        while pending:
            current = pending.pop()
            seen.add(current)
            pending.update(links[current] - seen)
        self.assertSetEqual(seen, set(articles))
