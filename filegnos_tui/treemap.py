"""A terminal area map of categories reported by the socket API.

No classification or filesystem inspection happens here. A cell cannot express
arbitrarily small areas: categories which round to zero cells remain reachable
with the arrow keys and are counted in the footer.
"""

from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Mapping

from rich.text import Text
from textual import events
from textual.binding import Binding
from textual.message import Message
from textual.widget import Widget


@dataclass(frozen=True)
class Rectangle:
    category: str
    x: int
    y: int
    width: int
    height: int
    bytes: int

    def contains(self, x: int, y: int) -> bool:
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height


def _amount(value: object) -> int:
    return value if type(value) is int and value > 0 else 0


def layout_treemap(categories: Mapping[str, Mapping], width: int, height: int) -> list[Rectangle]:
    """Partition an integer cell grid by positive byte counts.

    Binary, weight-balanced cuts preserve a rectangular tiling. Cuts round to
    the nearest cell; a side smaller than half a cell is omitted rather than
    exaggerated to a minimum area. The remaining categories cover the grid.
    Terminal characters are treated as approximately twice as tall as wide.
    """
    if width <= 0 or height <= 0:
        return []
    items = sorted(((str(name), _amount(values.get("bytes")))
                    for name, values in categories.items()), key=lambda pair: (-pair[1], pair[0]))
    items = [item for item in items if item[1]]
    if not items:
        return []
    pending = [(items, 0, 0, width, height)]
    rectangles: list[Rectangle] = []
    while pending:
        group, x, y, w, h = pending.pop()
        if len(group) == 1 or w * h == 1:
            name, amount = group[0]
            rectangles.append(Rectangle(name, x, y, w, h, amount))
            continue
        total = sum(amount for _, amount in group)
        running = 0
        candidates = []
        for index, (_, amount) in enumerate(group[:-1], 1):
            running += amount
            candidates.append((abs(total - 2 * running), index, running))
        _, cut, first_total = min(candidates)
        horizontal = w >= 2 * h if w > 1 and h > 1 else w > 1
        extent = w if horizontal else h
        # Integer arithmetic avoids float overflow for unusually large counts.
        first_extent = (2 * extent * first_total + total) // (2 * total)
        if first_extent == 0:
            pending.append((group[cut:], x, y, w, h))
        elif first_extent == extent:
            pending.append((group[:cut], x, y, w, h))
        elif horizontal:
            pending.append((group[cut:], x + first_extent, y, w - first_extent, h))
            pending.append((group[:cut], x, y, first_extent, h))
        else:
            pending.append((group[cut:], x, y + first_extent, w, h - first_extent))
            pending.append((group[:cut], x, y, w, first_extent))
    return rectangles


def _size(amount: int) -> str:
    value = amount
    for suffix in ("B", "KiB", "MiB", "GiB", "TiB", "PiB"):
        if value < 1024 or suffix == "PiB":
            return f"{value:,} B" if suffix == "B" else f"{value:.1f} {suffix}"
        value /= 1024
    return str(amount)


def _plain(value: str, *, ascii_only: bool = False) -> str:
    text = "".join(character if character.isprintable() else "?" for character in value)
    return text.encode("ascii", "replace").decode("ascii") if ascii_only else text


class DiskMap(Widget):
    """An interactive, keyboard-accessible view of existing category totals."""

    can_focus = True
    DEFAULT_CSS = """
    DiskMap {
        height: 1fr;
        min-height: 7;
        min-width: 12;
        background: #101935;
        color: #e8ecf1;
        overflow: hidden hidden;
    }
    DiskMap:focus { outline: solid #f4d35e; }
    """
    BINDINGS = [
        Binding("left,up", "previous", "Previous category", show=False),
        Binding("right,down", "next", "Next category", show=False),
        Binding("home", "first", "First category", show=False),
        Binding("end", "last", "Last category", show=False),
        Binding("enter,space", "select", "Browse category", show=False),
    ]
    PALETTE = ("#164b6c", "#54478c", "#1c6758", "#77512d", "#6e3754", "#304780", "#635f2a")

    class CategorySelected(Message):
        """Request a search for this exact server-provided category."""

        def __init__(self, category: str) -> None:
            self.category = category
            super().__init__()

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.categories: dict[str, dict] = {}
        self.selected_category: str | None = None
        self._rectangles: list[Rectangle] = []
        self._loaded = False
        self.tooltip = "Category areas follow saved byte totals. Arrow keys select; Enter opens a search."

    def set_categories(self, categories: Mapping[str, Mapping]) -> None:
        """Replace totals; preserve the cursor if the category still exists."""
        self.categories = dict(sorted(((str(name), dict(values)) for name, values in categories.items()),
                                      key=lambda pair: (-_amount(pair[1].get("bytes")), pair[0])))
        if self.selected_category not in self.categories:
            self.selected_category = next(iter(self.categories), None)
        self._loaded = True
        self.refresh()

    def _move(self, step: int) -> None:
        names = list(self.categories)
        if names:
            current = names.index(self.selected_category) if self.selected_category in names else 0
            self.selected_category = names[(current + step) % len(names)]
            self.refresh()

    def action_previous(self) -> None:
        self._move(-1)

    def action_next(self) -> None:
        self._move(1)

    def action_first(self) -> None:
        self.selected_category = next(iter(self.categories), None)
        self.refresh()

    def action_last(self) -> None:
        self.selected_category = next(reversed(self.categories), None)
        self.refresh()

    def action_select(self) -> None:
        if self.selected_category is not None:
            self.post_message(self.CategorySelected(self.selected_category))

    def on_click(self, event: events.Click) -> None:
        offset = event.get_content_offset(self)
        if offset is None:
            return
        for rectangle in self._rectangles:
            if rectangle.contains(offset.x, offset.y):
                self.selected_category = rectangle.category
                self.focus()
                self.refresh()
                self.action_select()
                event.stop()
                return

    def render(self) -> Text:
        width, height = self.content_size
        width, height = max(1, width), max(1, height)
        map_height = max(1, height - 2)
        self._rectangles = layout_treemap(self.categories, width, map_height)
        if not self._rectangles:
            if not self._loaded:
                message = "Choose an indexed directory to load its disk map."
            elif self.categories:
                message = "No measured bytes to draw. Categories remain selectable below."
            else:
                message = "No regular-file categories in this selection."
            result = Text(message, style="italic #a9bed4")
            result.truncate(width)
            result.append("\n" * max(1, map_height))
        else:
            chars = [[" "] * width for _ in range(map_height)]
            styles = [["#b5c8dc on #101935"] * width for _ in range(map_height)]
            color_indices = {name: index for index, name in enumerate(self.categories)}
            for rectangle in self._rectangles:
                selected = rectangle.category == self.selected_category
                bg = self.PALETTE[color_indices[rectangle.category] % len(self.PALETTE)]
                style = f"{'bold #fff0a5' if selected else '#e0e7ef'} on {bg}"
                x, y, w, h = rectangle.x, rectangle.y, rectangle.width, rectangle.height
                for row in range(y, y + h):
                    for column in range(x, x + w):
                        styles[row][column] = style
                if w >= 3 and h >= 3:
                    for column in range(x + 1, x + w - 1):
                        chars[y][column] = chars[y + h - 1][column] = "─"
                    for row in range(y + 1, y + h - 1):
                        chars[row][x] = chars[row][x + w - 1] = "│"
                    chars[y][x], chars[y][x + w - 1] = "┌", "┐"
                    chars[y + h - 1][x], chars[y + h - 1][x + w - 1] = "└", "┘"
                    label = _plain(rectangle.category.replace("_", " "), ascii_only=True)
                    available = w - 2
                    label = label if len(label) <= available else label[:max(0, available - 1)] + "~"
                    label_y = y + max(1, (h - 1) // 2)
                    label_x = x + 1 + max(0, (available - len(label)) // 2)
                    for column, character in enumerate(label):
                        chars[label_y][label_x + column] = character
                    size = _size(rectangle.bytes)
                    if h >= 5 and len(size) <= available:
                        start = x + 1 + (available - len(size)) // 2
                        for column, character in enumerate(size):
                            chars[label_y + 1][start + column] = character
                elif w >= 4:
                    # A 24-line terminal can leave only one or two map rows.
                    # Preserve labels even when a border would consume them.
                    label = _plain(rectangle.category.replace("_", " "), ascii_only=True)
                    available = w - 1
                    if len(label) > available:
                        label = label[:max(0, available - 1)] + "~"
                    start = x + max(0, (w - len(label)) // 2)
                    row = y + (h - 1) // 2
                    for column, character in enumerate(label):
                        chars[row][start + column] = character
            result = Text(no_wrap=True, overflow="crop")
            for row in range(map_height):
                # Combine runs to keep Rich spans bounded by the map geometry.
                start = 0
                for column in range(1, width + 1):
                    if column == width or styles[row][column] != styles[row][start]:
                        result.append("".join(chars[row][start:column]), styles[row][start])
                        start = column
                result.append("\n")
        if self.selected_category is not None:
            name = self.selected_category
            info = self.categories[name]
            amount = _amount(info.get("bytes"))
            total = sum(_amount(value.get("bytes")) for value in self.categories.values())
            percent = amount * 100 / total if total else 0
            legend = Text(f"> {_plain(name)}  {_size(amount)}  {percent:.1f}%  "
                          f"{_amount(info.get('files')):,} files", style="bold #f4d35e")
            legend.truncate(width, overflow="ellipsis")
            result.append_text(legend)
        result.append("\n")
        hidden = len(self.categories) - len(self._rectangles)
        hint = "Arrows: select  Enter: browse"
        if hidden:
            hint = f"{hidden} tiny/zero | " + hint
        footer = Text(hint, style="#a9bed4")
        footer.truncate(width, overflow="ellipsis")
        result.append_text(footer)
        return result
