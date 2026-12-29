"""Keep the retro desktop dense without losing keyboard interaction."""

from __future__ import annotations

import unittest

try:
    import textual
except ImportError:
    textual = None
else:
    from textual.containers import VerticalScroll
    from textual.geometry import Region
    from textual.widgets import Button, Input, Markdown, Select
    from filegnos_tui.app import FilegnosApp


@unittest.skipUnless(textual is not None, "Install filegnos[tui] for terminal UI tests")
class TerminalDensityTests(unittest.IsolatedAsyncioTestCase):
    async def settle(self, app, pilot):
        for _ in range(2):
            await pilot.pause()
            await app.workers.wait_for_complete()
        await pilot.pause()

    async def test_controls_use_one_row_and_leave_space_for_library_text(self):
        controls = {
            "tree": ("nav-tree", "roots", "metric", "parent", "files-prev", "files-next", "inspect-current"),
            "search": ("query", "category", "language", "repository", "manifest", "filter-venv",
                       "filter-cache", "filter-dependency", "find", "results-prev", "results-next"),
            "engines": ("engine-table-prev", "engine-table-next", "engine-dossier"),
            "library": ("article-query", "article-section", "nav-library"),
        }
        for dimensions in ((120, 40), (80, 24)):
            with self.subTest(size=dimensions):
                app = FilegnosApp(offline=True)
                async with app.run_test(size=dimensions) as pilot:
                    await self.settle(app, pilot)
                    for view, identifiers in controls.items():
                        app.action_view(view)
                        await self.settle(app, pilot)
                        for identifier in identifiers:
                            widget = app.query_one("#" + identifier)
                            with self.subTest(view=view, widget=identifier):
                                self.assertIsInstance(widget, (Button, Input, Select))
                                self.assertEqual(widget.region.height, 1)
                                self.assertGreater(widget.region.width, 0)
                                self.assertGreaterEqual(widget.region.y, 0)
                                self.assertLessEqual(widget.region.bottom, dimensions[1])
                    for identifier, label in (("nav-tree", "F2 Tree"), ("nav-areas", "F3 Areas"),
                                              ("nav-search", "F4 Search"), ("nav-engines", "F5 Engines"),
                                              ("nav-library", "F6 Library"), ("nav-status", "F7 Status")):
                        button = app.query_one("#" + identifier, Button)
                        # The label property can be complete while padding or
                        # wrapping silently clips the sole rendered row.
                        painted = "".join(strip.text for strip in button.render_lines(
                            Region(0, 0, button.size.width, 1)))
                        self.assertIn(label, painted, f"Truncated one-row menu label: {identifier}")
                    app.show_article("people/geoffrey-hinton")
                    await self.settle(app, pilot)
                    reader = app.query_one("#article-reader", VerticalScroll)
                    self.assertGreaterEqual(reader.region.height, 20 if dimensions[1] == 40 else 6)
                    self.assertGreaterEqual(reader.region.width, 24)
                    viewport = reader.content_region
                    visible_text_rows = set()
                    for block in app.query_one("#article", Markdown).query("MarkdownParagraph"):
                        region = block.region
                        visible_text_rows.update(range(max(region.y, viewport.y), min(region.bottom, viewport.bottom)))
                    self.assertGreaterEqual(len(visible_text_rows), 2)

    async def test_dropdown_selection_and_escape_do_not_push_main_content(self):
        for dimensions in ((120, 40), (80, 24)):
            with self.subTest(size=dimensions):
                app = FilegnosApp(offline=True)
                async with app.run_test(size=dimensions) as pilot:
                    await self.settle(app, pilot)
                    app.action_view("tree")
                    await self.settle(app, pilot)
                    metric = app.query_one("#metric", Select)
                    body = app.query_one("#views")
                    original_region = body.region
                    self.assertEqual(metric.value, "logical-paths")
                    metric.focus()
                    await pilot.press("enter")
                    await pilot.pause()
                    self.assertTrue(metric.expanded)
                    self.assertEqual(body.region, original_region)
                    self.assertEqual(metric.region.height, 1)
                    overlay = metric.query_one("SelectOverlay")
                    self.assertGreater(overlay.region.height, 1)
                    await pilot.press("down", "enter")
                    await self.settle(app, pilot)
                    self.assertFalse(metric.expanded)
                    self.assertEqual(metric.value, "logical-unique")
                    self.assertEqual(app.metric, "logical-unique")
                    self.assertEqual(body.region, original_region)
                    metric.focus()
                    await pilot.press("enter", "down", "escape")
                    await pilot.pause()
                    self.assertFalse(metric.expanded)
                    self.assertEqual(metric.value, "logical-unique")
                    self.assertEqual(body.region, original_region)

    async def test_one_row_controls_keep_a_visible_focus_style(self):
        app = FilegnosApp(offline=True)
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            app.action_view("search")
            await self.settle(app, pilot)
            for identifier in ("language", "filter-cache", "find"):
                with self.subTest(widget=identifier):
                    app.query_one("#query", Input).focus()
                    await pilot.pause()
                    widget = app.query_one("#" + identifier)
                    painted = widget.query_one("SelectCurrent") if isinstance(widget, Select) else widget
                    unfocused = (painted.rich_style, painted.styles.border, painted.styles.outline)
                    widget.focus()
                    await pilot.pause()
                    self.assertTrue(widget.has_focus)
                    self.assertEqual(widget.region.height, 1)
                    focused = (painted.rich_style, painted.styles.border, painted.styles.outline)
                    self.assertNotEqual(focused, unfocused, "Keyboard focus must remain visible after removing borders")


if __name__ == "__main__":
    unittest.main()
