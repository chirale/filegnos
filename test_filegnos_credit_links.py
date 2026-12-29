"""Offline image records, independent of the article's Markdown and history."""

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
    from textual.widgets import Button, Input, Markdown, TabbedContent
    from filegnos_tui.app import FilegnosApp, ImageCredits
    from filegnos_tui.portraits import Portrait


@unittest.skipUnless(textual is not None, "Install filegnos[tui] for portrait interaction tests")
class CreditLinkTests(unittest.IsolatedAsyncioTestCase):
    async def settle(self, app, pilot):
        await pilot.pause()
        await app.workers.wait_for_complete()
        await pilot.pause()

    async def enlarged_portrait(self, record, pilot):
        # Activating Image schedules a recompose. The image name can be
        # available a frame before the new child has been laid out.
        preview = record.query_one("#preview-art", Portrait)
        async with asyncio.timeout(5):
            while True:
                await pilot.pause()
                if preview.size and any(child.size for child in preview.query(".portrait-unicode")):
                    return preview

    async def click_star(self, app, pilot):
        caption = app.query_one("#portrait .portrait-caption")
        caption.scroll_visible(animate=False)
        await pilot.pause()
        lines = caption.render_lines(Region(0, 0, caption.size.width, caption.size.height))
        stars = [(line.text.rindex("*"), y) for y, line in enumerate(lines) if "*" in line.text]
        self.assertTrue(stars, "The caption marker must be visibly rendered")
        x, y = stars[-1]
        panel = app.query_one("#portrait-panel")
        self.assertTrue(panel.content_region.contains(caption.region.x + x, caption.region.y + y))
        self.assertTrue(await pilot.click(caption, offset=(x, y)))
        await pilot.pause()

    async def test_mouse_and_keyboard_preserve_reading_position_at_both_sizes(self):
        for size in ((120, 40), (80, 24)):
            with self.subTest(viewport=size):
                app = FilegnosApp(offline=True)
                with mock.patch.object(app, "open_url") as browser, mock.patch.object(app, "rpc") as rpc:
                    async with app.run_test(size=size) as pilot:
                        await self.settle(app, pilot)
                        for identifier in ("people/geoffrey-hinton", "people/yann-lecun", "people/alan-turing"):
                            app.show_article(identifier)
                            await self.settle(app, pilot)
                            reader = app.query_one("#article-reader", VerticalScroll)
                            reader.scroll_end(animate=False)
                            await pilot.pause()
                            before = reader.scroll_offset
                            document = app.query_one("#article", Markdown)
                            self.assertNotIn("Image copyright", document.source)
                            await self.click_star(app, pilot)
                            self.assertIsInstance(app.screen, ImageCredits)
                            self.assertEqual(app.screen.article.id, identifier)
                            self.assertEqual(app.screen.query_one("#image-tabs", TabbedContent).active, "credits-tab")
                            self.assertEqual(len(app.screen.query("#credits-record .record-row")),
                                             len(app.current_article.portrait_copyright))
                            await pilot.press("escape")
                            await pilot.pause()
                            self.assertEqual(reader.scroll_offset, before)
                            self.assertIs(document, app.query_one("#article"))
                            caption = app.query_one("#portrait .portrait-caption")
                            caption.focus()
                            await pilot.press("enter")
                            self.assertIsInstance(app.screen, ImageCredits)
                            await pilot.click("#close-credits")
                            await pilot.pause()
                            self.assertIs(app.focused, caption)
                            self.assertEqual(reader.scroll_offset, before)
                            self.assertFalse(app._reading_history)
                browser.assert_not_called()
                rpc.assert_not_called()

    async def test_image_opens_preview_but_star_and_footer_open_credits(self):
        app = FilegnosApp(offline=True, start_article="people/yann-lecun")
        async with app.run_test(size=(110, 32)) as pilot:
            await self.settle(app, pilot)
            await pilot.click("#portrait .portrait-unicode", offset=(3, 2))
            await pilot.pause()
            self.assertIsInstance(app.screen, ImageCredits)
            preview = await self.enlarged_portrait(app.screen, pilot)
            self.assertEqual(app.screen.query_one("#image-tabs", TabbedContent).active, "image-tab")
            self.assertEqual(preview.image_name, app.current_article.portrait_image)
            self.assertGreater(preview.size.height, 5)
            await pilot.press("escape")
            await pilot.pause()
            await self.click_star(app, pilot)
            self.assertEqual(app.screen.query_one("#image-tabs", TabbedContent).active, "credits-tab")
            await pilot.press("escape")
            await pilot.pause()
            await pilot.click("#image-credits")
            await pilot.pause()
            self.assertEqual(app.screen.query_one("#image-tabs", TabbedContent).active, "credits-tab")

    async def test_macos_preview_requires_an_explicit_action_and_handles_failure(self):
        app = FilegnosApp(offline=True, start_article="people/yann-lecun")
        with mock.patch("filegnos_tui.app.MACOS_PREVIEW", True), \
                mock.patch("filegnos_tui.app.open_in_preview") as launch:
            async with app.run_test(size=(80, 24)) as pilot:
                await self.settle(app, pilot)
                await pilot.click("#portrait .portrait-unicode", offset=(3, 2))
                await pilot.pause()
                screen = app.screen
                button = screen.query_one("#open-preview", Button)
                self.assertTrue(button.is_on_screen)
                launch.assert_not_called()
                # The second activation shouldn't depend on animation timing.
                button.active_effect_duration = 0
                button.focus()
                await pilot.press("enter")
                await pilot.pause()
                launch.assert_called_once_with("content/portraits/lecun.png")
                launch.side_effect = OSError("Preview unavailable")
                with mock.patch.object(screen, "notify") as notify:
                    await pilot.click("#open-preview")
                    await pilot.pause()
                    notify.assert_called_once_with("Could not open this PNG in Preview.", severity="warning")
                self.assertIs(app.screen, screen)
                await pilot.press("escape")
                self.assertEqual(app.current_article.id, "people/yann-lecun")

    async def test_footer_opens_source_addresses_generation_and_preview(self):
        app = FilegnosApp(offline=True, start_article="models/qwen")
        async with app.run_test(size=(110, 30)) as pilot:
            await self.settle(app, pilot)
            footer = app.query_one("#image-credits", Button)
            footer.focus()
            await pilot.press("enter")
            record = app.screen
            self.assertIsInstance(record, ImageCredits)
            link = record.query_one("#credits-record Button.record-link", Button)
            with mock.patch.object(app, "copy_to_clipboard") as copy:
                link.focus()
                await pilot.press("enter")
                copy.assert_called_once_with(link.name)
                self.assertEqual(link.name, "https://creativecommons.org/licenses/by/4.0/")
            tabs = record.query_one("#image-tabs", TabbedContent)
            tabs.active = "generation-tab"
            await pilot.pause()
            self.assertIn("qwen.png", str(record.query_one("#generation-record .record-value").content))
            self.assertIn(app.portrait_backend.reason, str(record.query_one("#portrait-mode").content))
            tabs.active = "image-tab"
            preview = await self.enlarged_portrait(record, pilot)
            self.assertEqual(preview.image_name, app.current_article.portrait_image)
            self.assertGreater(preview.size.width, 40)
            self.assertGreater(preview.size.height, 5)
            await pilot.press("escape")
            await pilot.pause()
            self.assertIs(app.focused, footer)
            app.query_one("#article-query", Input).value = "this query cannot match any existing article"
            await self.settle(app, pilot)
            self.assertFalse(footer.display)
            app.open_image_credits()
            self.assertNotIsInstance(app.screen, ImageCredits)

    async def test_queued_requests_and_missing_metadata_are_harmless(self):
        app = FilegnosApp(offline=True, start_article="people/geoffrey-hinton")
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            stale = Portrait.CreditsRequested(app.query_one("#portrait", Portrait))
            app.show_article("people/yann-lecun")
            app.post_message(stale)
            await self.settle(app, pilot)
            self.assertNotIsInstance(app.screen, ImageCredits)
            old = app.current_article
            app.article_by_id[old.id] = replace(old, portrait_copyright=())
            app.show_article(old.id)
            await self.settle(app, pilot)
            self.assertFalse(app.query_one("#image-credits").display)
            await self.click_star(app, pilot)
            self.assertNotIsInstance(app.screen, ImageCredits)

    async def test_credits_do_not_wait_for_pending_markdown(self):
        app = FilegnosApp(offline=True, start_article="people/geoffrey-hinton")
        async with app.run_test(size=(80, 24)) as pilot:
            await self.settle(app, pilot)
            markdown = app.query_one("#article", Markdown)
            update = markdown.update
            started, release = asyncio.Event(), asyncio.Event()

            async def delayed(body):
                started.set()
                await release.wait()
                await update(body)

            with mock.patch.object(markdown, "update", side_effect=delayed):
                app.show_article("people/yann-lecun")
                await asyncio.wait_for(started.wait(), 8)
                try:
                    await pilot.pause()
                    self.assertTrue(await pilot.click("#image-credits"))
                    self.assertIsInstance(app.screen, ImageCredits)
                    self.assertEqual(app.screen.article.id, "people/yann-lecun")
                finally:
                    release.set()
                await self.settle(app, pilot)
                await pilot.press("escape")
                await pilot.pause()
                self.assertIn("Patterns across the page", markdown.source)


if __name__ == "__main__":
    unittest.main()
