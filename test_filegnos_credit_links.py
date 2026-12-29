"""Local portrait credit navigation by mouse and keyboard."""

from __future__ import annotations

import asyncio
from dataclasses import replace
import unittest
from unittest import mock

try:
    import textual
    from PIL import Image
except ImportError:
    textual = None
else:
    from textual.containers import VerticalScroll
    from textual.geometry import Region
    from textual.widgets import Markdown
    from filegnos_tui.app import FilegnosApp
    from filegnos_tui.portraits import Portrait


@unittest.skipUnless(textual is not None, "Install filegnos[tui] for portrait interaction tests")
class CreditLinkTests(unittest.IsolatedAsyncioTestCase):
    async def settle(self, app, pilot):
        await pilot.pause()
        await app.workers.wait_for_complete()
        await pilot.pause()

    def credit_heading(self, app):
        headings = [heading for heading in app.query_one("#article", Markdown).query("MarkdownH2")
                    if str(heading.content).strip() == "* Image copyright"]
        return headings[-1]

    async def visible_caption(self, app, pilot):
        caption = app.query_one("#portrait .portrait-caption")
        caption.scroll_visible(animate=False)
        await pilot.pause()
        return caption

    async def click_star(self, app, pilot, caption):
        lines = caption.render_lines(Region(0, 0, caption.size.width, caption.size.height))
        stars = [(line.text.rindex("*"), y) for y, line in enumerate(lines) if "*" in line.text]
        self.assertTrue(stars, "The caption marker must be visibly rendered")
        x, y = stars[-1]
        panel = app.query_one("#portrait-panel")
        self.assertTrue(panel.content_region.contains(caption.region.x + x, caption.region.y + y))
        self.assertTrue(await pilot.click(caption, offset=(x, y)))
        await self.settle(app, pilot)

    def assert_credits_at_top(self, app, heading, portrait_region, panel_offset):
        reader = app.query_one("#article-reader", VerticalScroll)
        self.assertGreater(reader.scroll_y, 0)
        self.assertEqual(heading.region.y, reader.content_region.y)
        self.assertIs(app.focused, reader)
        self.assertIs(self.credit_heading(app), heading, "Navigating credits must not rebuild the article")
        self.assertEqual(app.query_one("#portrait").region, portrait_region)
        self.assertEqual(app.query_one("#portrait-panel").scroll_offset, panel_offset)

    async def test_mouse_and_enter_reveal_cc_by_and_cc0_credits_at_both_sizes(self):
        with mock.patch("filegnos_tui.portraits._probe") as probe, \
                mock.patch("webbrowser.open") as browser:
            for viewport in ((120, 40), (80, 24)):
                with self.subTest(viewport=viewport):
                    app = FilegnosApp(offline=True)
                    with mock.patch.object(app, "open_url") as open_url:
                        async with app.run_test(size=viewport) as pilot:
                            await self.settle(app, pilot)
                            for identifier in ("people/geoffrey-hinton", "people/yann-lecun"):
                                with self.subTest(article=identifier):
                                    app.show_article(identifier)
                                    await self.settle(app, pilot)
                                    heading = self.credit_heading(app)
                                    reader = app.query_one("#article-reader", VerticalScroll)
                                    self.assertEqual(reader.scroll_y, 0)
                                    caption = await self.visible_caption(app, pilot)
                                    portrait_region = app.query_one("#portrait").region
                                    panel_offset = app.query_one("#portrait-panel").scroll_offset
                                    await self.click_star(app, pilot, caption)
                                    self.assert_credits_at_top(app, heading, portrait_region, panel_offset)

                                    reader.scroll_home(animate=False)
                                    caption.focus()
                                    await pilot.pause()
                                    portrait_region = app.query_one("#portrait").region
                                    panel_offset = app.query_one("#portrait-panel").scroll_offset
                                    await pilot.press("enter")
                                    await self.settle(app, pilot)
                                    self.assert_credits_at_top(app, heading, portrait_region, panel_offset)
                        open_url.assert_not_called()
            probe.assert_not_called()
            browser.assert_not_called()

    async def test_queued_request_does_not_scroll_a_replacement_article(self):
        app = FilegnosApp(offline=True)
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            app.show_article("people/geoffrey-hinton")
            old_request = Portrait.CreditsRequested(app.query_one("#portrait", Portrait))
            app.show_article("people/yann-lecun")
            app.post_message(old_request)
            await self.settle(app, pilot)
            self.assertEqual(app.current_article.id, "people/yann-lecun")
            self.assertEqual(app.query_one("#article-reader").scroll_y, 0)

            # An unrelated earlier heading must not replace the generated footer target.
            original = app.article_by_id["people/yann-lecun"]
            altered = replace(original, body="# Yann LeCun\n\n## \\* Image copyright\n\n"
                              "An earlier reference heading.\n\n" + original.body)
            app.article_by_id[original.id] = altered
            app.show_article(original.id)
            await self.settle(app, pilot)
            headings = [h for h in app.query_one("#article").query("MarkdownH2")
                        if str(h.content).strip() == "* Image copyright"]
            self.assertEqual(len(headings), 2)
            caption = await self.visible_caption(app, pilot)
            portrait_region = app.query_one("#portrait").region
            panel_offset = app.query_one("#portrait-panel").scroll_offset
            await self.click_star(app, pilot, caption)
            self.assert_credits_at_top(app, headings[-1], portrait_region, panel_offset)

    async def test_click_during_pending_markdown_render_waits_without_deadlock(self):
        app = FilegnosApp(offline=True)
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            markdown = app.query_one("#article", Markdown)
            update = markdown.update
            started, release, credit_waiting = asyncio.Event(), asyncio.Event(), asyncio.Event()

            async def delayed_update(body):
                started.set()
                await release.wait()
                await update(body)

            with mock.patch.object(markdown, "update", side_effect=delayed_update) as updating:
                app.show_article("people/yann-lecun")
                await asyncio.wait_for(started.wait(), 8)
                await pilot.pause()
                caption = await self.visible_caption(app, pilot)
                portrait_region = app.query_one("#portrait").region
                panel_offset = app.query_one("#portrait-panel").scroll_offset
                rendered = app._article_render
                wait = rendered.wait

                async def observe_wait():
                    credit_waiting.set()
                    return await wait()

                with mock.patch.object(rendered, "wait", side_effect=observe_wait):
                    clicking = asyncio.create_task(self.click_star(app, pilot, caption))
                    try:
                        # The real mouse message reaches the app while Markdown
                        # is still waiting to mount its replacement document.
                        await asyncio.wait_for(credit_waiting.wait(), 8)
                    finally:
                        release.set()
                    await asyncio.wait_for(clicking, 8)
                updating.assert_called_once()
                self.assert_credits_at_top(app, self.credit_heading(app), portrait_region, panel_offset)

    async def test_missing_credit_metadata_or_heading_is_harmless(self):
        app = FilegnosApp(offline=True)
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            original = app.article_by_id["people/geoffrey-hinton"]
            for copyright_note in ("", original.portrait_copyright):
                with self.subTest(metadata=bool(copyright_note)):
                    article = replace(original, body="# Missing credits\n\n" + "Readable text.\n\n" * 40,
                                      portrait_copyright=copyright_note)
                    app.article_by_id[original.id] = article
                    app.show_article(original.id)
                    await self.settle(app, pilot)
                    caption = await self.visible_caption(app, pilot)
                    await self.click_star(app, pilot, caption)
                    self.assertEqual(app.query_one("#article-reader").scroll_y, 0)
                    caption.focus()
                    await pilot.press("enter")
                    await self.settle(app, pilot)
                    self.assertEqual(app.query_one("#article-reader").scroll_y, 0)


if __name__ == "__main__":
    unittest.main()
