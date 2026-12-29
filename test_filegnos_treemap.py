"""Geometry and interaction tests for the optional terminal disk map."""

import importlib.util
import random
import unittest


HAS_TEXTUAL = importlib.util.find_spec("textual") is not None
if HAS_TEXTUAL:
    from textual.app import App
    from filegnos_tui.treemap import DiskMap, layout_treemap


@unittest.skipUnless(HAS_TEXTUAL, "install filegnos[tui] for terminal UI tests")
class TreemapGeometryTests(unittest.TestCase):
    def assert_tiling(self, categories, width, height):
        rectangles = layout_treemap(categories, width, height)
        cells = set()
        for rectangle in rectangles:
            self.assertGreater(rectangle.width, 0)
            self.assertGreater(rectangle.height, 0)
            self.assertGreater(rectangle.bytes, 0)
            self.assertIn(rectangle.category, categories)
            for x in range(rectangle.x, rectangle.x + rectangle.width):
                for y in range(rectangle.y, rectangle.y + rectangle.height):
                    self.assertTrue(0 <= x < width and 0 <= y < height)
                    self.assertNotIn((x, y), cells)
                    cells.add((x, y))
        self.assertEqual(len(cells), width * height)
        return rectangles

    def test_equal_areas_and_exact_split(self):
        categories = {"model": {"bytes": 300}, "source": {"bytes": 100}}
        rectangles = self.assert_tiling(categories, 40, 20)
        areas = {r.category: r.width * r.height for r in rectangles}
        self.assertEqual(areas, {"model": 600, "source": 200})
        self.assertEqual(layout_treemap(categories, 40, 20), rectangles)

    def test_random_sizes_tile_without_overlap_or_new_categories(self):
        randomizer = random.Random(42)
        for _ in range(100):
            categories = {f"category-{index}": {"bytes": randomizer.randrange(1, 100000)}
                          for index in range(randomizer.randrange(1, 30))}
            self.assert_tiling(categories, randomizer.randrange(1, 90), randomizer.randrange(1, 35))

    def test_tiny_and_zero_categories_do_not_distort_large_area(self):
        rectangles = self.assert_tiling({"large": {"bytes": 10**80}, "tiny": {"bytes": 1},
                                        "zero": {"bytes": 0}}, 80, 20)
        self.assertEqual([r.category for r in rectangles], ["large"])

    def test_empty_and_unmeasured_categories(self):
        for categories in ({}, {"unknown": {"bytes": None}}, {"zero": {"bytes": 0}},
                           {"negative": {"bytes": -1}}, {"boolean": {"bytes": True}}):
            self.assertEqual(layout_treemap(categories, 80, 20), [])
        self.assertEqual(layout_treemap({"source": {"bytes": 1}}, 0, 20), [])
        self.assertEqual(layout_treemap({"source": {"bytes": 1}}, 80, 0), [])


@unittest.skipUnless(HAS_TEXTUAL, "install filegnos[tui] for terminal UI tests")
class TreemapInteractionTests(unittest.IsolatedAsyncioTestCase):
    async def test_short_map_keeps_labels_and_hidden_category_count(self):
        class ShortMapApp(App):
            CSS = "DiskMap { min-height: 4; height: 4; }"

            def compose(self):
                yield DiskMap(id="map")

        app = ShortMapApp()
        async with app.run_test(size=(50, 12)) as pilot:
            widget = app.query_one(DiskMap)
            widget.set_categories({"model": {"bytes": 30_000}, "source": {"bytes": 10_000},
                                   "tiny": {"bytes": 1}})
            await pilot.pause()
            lines = widget.render().plain.splitlines()
            self.assertEqual(len(lines), 4)
            self.assertIn("model", lines[0])
            self.assertIn("source", lines[0])
            self.assertTrue(lines[-1].startswith("1 tiny/zero"))

    async def test_keyboard_reaches_categories_too_small_to_draw(self):
        class MapApp(App):
            selected = None

            def compose(self):
                yield DiskMap(id="map")

            def on_disk_map_category_selected(self, event):
                self.selected = event.category

        app = MapApp()
        async with app.run_test(size=(80, 24)) as pilot:
            widget = app.query_one(DiskMap)
            widget.set_categories({"model": {"bytes": 10**30, "files": 1},
                                   "tiny": {"bytes": 1, "files": 1},
                                   "zero": {"bytes": 0, "files": 1}})
            widget.focus()
            await pilot.press("right", "enter")
            self.assertEqual(app.selected, "tiny")
            await pilot.press("end", "enter")
            self.assertEqual(app.selected, "zero")
            widget.set_categories({"zero": {"bytes": 0}})
            self.assertEqual(widget.selected_category, "zero")
            self.assertIn("No measured bytes", widget.render().plain)

    async def test_mouse_selects_rectangle_and_resize_updates_hit_regions(self):
        class MapApp(App):
            selected = None

            def compose(self):
                yield DiskMap(id="map")

            def on_disk_map_category_selected(self, event):
                self.selected = event.category

        app = MapApp()
        async with app.run_test(size=(80, 24)) as pilot:
            widget = app.query_one(DiskMap)
            widget.set_categories({"model": {"bytes": 3}, "source": {"bytes": 1}})
            await pilot.pause()
            rectangle = next(r for r in widget._rectangles if r.category == "source")
            await pilot.click("#map", offset=(rectangle.x + 1, rectangle.y + 1))
            self.assertEqual(app.selected, "source")
            await pilot.resize_terminal(40, 12)
            await pilot.pause()
            self.assertEqual(sum(r.width * r.height for r in widget._rectangles), 40 * 10)


if __name__ == "__main__":
    unittest.main()
