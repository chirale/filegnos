# Gazette illustrations

The 73 encyclopedia cards use 72 local PNGs. The DwarfStar dossier and
Salvatore Sanfilippo’s biography share a portrait and attribution. Project
documentation has no illustration.

## Reading the image record

Click the illustration to open **Image** directly. To start on **Credits**,
choose **Image credits & PNG generation** in the footer or the asterisk in
the caption. Both credit controls support Tab and Enter. Esc returns to the
article at the same reading position.

- **Credits** identifies the original work, creator, copyright notices,
  license or public-domain basis, source addresses and changes. Use
  **Copy URL** to request a clipboard copy on compatible terminals.
- **PNG generation** identifies the source file by name and SHA-256 digest.
  It includes the rendering method, any image-generation prompt and the
  terminal display mode.
- **Image** shows a larger, scrollable version of the same PNG. This is
  especially useful for diagrams with labels. On macOS, activate **Open PNG
  in Preview** by click or Enter to inspect the full-resolution file.
  Apple Terminal displays a high-contrast Unicode rendition inside the atlas.

The client reads these records offline. It never requests an external image
or opens a browser when you view the credits.

## How images are prepared

Eight square portraits use the built-in ImageGen tool to adapt photographs
into grayscale newspaper pixel art. Each preserves the person’s pose and
distinctive features. The [prompt manifest](../filegnos_tui/content/portrait-prompts.json)
records the instructions and the digest of each corresponding source.

The other 64 works use direct rendering. SVGs are rasterized with librsvg.
Figures and photographs are placed on a neutral background, fitted inside
1450 × 1450 pixels without changing their proportions and rendered with
16 gray levels and 4 × 4 ordered dithering. This keeps scientific labels and
chart geometry intact. The terminal scales the PNG to the available space.
Color-coded series can be harder to distinguish in grayscale. The record
links to the original for reference.

Some illustrations show a person’s research or a tool’s platform. Captions
identify what is depicted. The Alan Turing article uses a diagram of the
imitation game. The [source notes](../filegnos_tui/content/portraits/SOURCES.md#excluded-alan-turing-photographs)
explain why the two historical photographs were excluded.

## Distribution and reuse

The [source registry](../filegnos_tui/content/portrait-sources.json) and
[human-readable credits](../filegnos_tui/content/portraits/SOURCES.md)
travel with the PNGs in the wheel and source distribution. Original artwork
is archived separately. Each record names the acquired file, including its
extension, and provides an integrity digest. Separate cards about the
DeepSeek organization and its models use different source figures.

Source terms are independent of the Apache-2.0 software license. Preserve
the author, license, source links, notices and modification history when
reusing a CC BY work. For CC0 and public-domain images, the registry
documents provenance. Marks and personality rights remain separate.
