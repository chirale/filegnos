# Newspaper portrait artwork

The encyclopedia includes six PNG adaptations of the supplied photographs
whose filenames end in `-original`. The photographs' source records were
provided in `immagini-pubbliche-filegnos.md` and are preserved in
[`SOURCES.md`](../filegnos_tui/content/portraits/SOURCES.md). The original files
are archived unchanged, with their embedded metadata, in the user's
`~/Documents/filegnos-original` directory. They are outside the checkout and
are not required at runtime.

Each photograph was inspected and edited with the built-in **image_gen** tool,
one call per asset. No CLI/API fallback was used. The output follows the source
person's appearance, pose, hairstyle and clothing; it is a stylized adaptation,
not an archival photograph. No SimCity game artwork was copied.

## Art direction and prompts

The common art direction is an early-1990s newspaper illustration inspired
by the grayscale newspaper look of SimCity 2000: square head-and-shoulders
portraits, crisp pixel clusters, ordered
dithering, restrained halftone shadows and a light paper background. Prompts
request a logical 192-pixel composition, neutral grays, no text and no logos.

The generated PNGs are preserved at their output resolution, including
generation provenance metadata. Their RGB encoding can contain small channel
differences. The renderer converts them to `L`
grayscale before either native protocol encoding or Unicode rendering,
so all displayed output is strictly neutral. The files are never modified
by the running application.

The complete final prompt, input filename and original-file SHA-256 for each
adaptation are recorded in
[`portrait-prompts.json`](../filegnos_tui/content/portrait-prompts.json).
The structured source, license and credit records live in
[`portrait-sources.json`](../filegnos_tui/content/portrait-sources.json).
These records and the six adaptations are included in the wheel and source
distribution. Original photographs are excluded from both packages; their
filenames and hashes identify the separately archived source material.

## Assets

| PNG in `filegnos_tui/content/portraits/` | Subject | Original photograph |
| --- | --- | --- |
| `hinton.png` | Geoffrey Hinton | `hinton-original.jpg`, CC BY 2.0 |
| `mccarthy.png` | John McCarthy | `mccarthy-original.jpg`, CC BY 2.0 |
| `lecun.png` | Yann LeCun | `lecun-original.jpg`, CC0 |
| `bengio.png` | Yoshua Bengio | `bengio-original.jpg`, CC0 1.0 |
| `fei.png` | Fei-Fei Li | `fei-original.jpg`, CC BY 2.0 |
| `sanfilippo.png` | Salvatore Sanfilippo | `sanfilippo-original.png`, CC BY 3.0 |

## Captions and credits

Captions contain concise English information about the person and occasion.
Every photograph caption ends with `*`, referring to **Image copyright** at the
bottom of that article, after the reading links. That section preserves the
author, title, source URLs, exact license or public-domain declaration, supplied
copyright notices and a description of the adaptation: square crop, grayscale
conversion, pixel art/dithering and background simplification. The photographs' licenses and
attribution requirements remain separate from the software's Apache-2.0
license. `SOURCES.md` is also included as a distribution license notice.

The caption's asterisk is clickable in both native-image and Unicode modes.
Tab followed by Enter activates the same jump. Navigation scrolls the current
article to its credit heading and leaves the portrait in place.

Public-domain and CC0 sources use the same caption and footnote layout as
CC BY sources. The footer distinguishes a CC0 dedication from a declared
public-domain status and preserves the source's explanation. Their credits
document provenance without implying an attribution requirement. Rights labels
are kept out of the caption in every case.

Georgi Gerganov has no image or text portrait, including in the llama.cpp
dossier. His biographical article remains available. The previously generated
PNGs were archived by the user outside the repository and are not restored or
assigned the photographs' licenses. Other engine and concept cards retain
their existing text illustrations.

Alan Turing's 1951 photo adaptation is excluded from the checkout, wheel and
source distribution while its public-domain rationale is unresolved. Commons
declares public domain, while the National Portrait Gallery asserts rights and
offers a restricted license for the portrait. The PNG, prompt and historical
source record are preserved in `~/Documents/filegnos-original/review-pending`.
His biography uses the existing text portrait without a photographic caption or
copyright footer. The exclusion is a distribution decision, not a finding that
the Commons declaration is legally invalid.

Unicode rendering uses the adapted PNG when possible. The remaining `.txt`
portraits are a last fallback if decoding is unavailable. Project Markdown is
read as text; it cannot provide image resource names.

## Distribution license review

The 2026-12-29 review checked the six active source declarations against the
linked Commons, Flickr and EPFL pages. LeCun's EPFL page explicitly declares
CC0; Bengio's Commons page declares CC0 1.0. Hinton, McCarthy and Fei-Fei Li
use CC BY 2.0, and Sanfilippo uses CC BY 3.0. The record preserves Hinton's
original Flickr title `RCZ_1307` as well as the descriptive Commons title,
and Fei-Fei Li's supplied `© ITU/R.Farrell` notice. Turing's disputed photograph
and all Gerganov artwork are absent from the distribution.

The [CC collection guidance](https://creativecommons.org/faq/#if-i-create-a-collection-that-includes-a-work-offered-under-a-cc-license-which-licenses-may-i-choose-for-the-collection)
allows separately licensed works in a collection while retaining each work's
terms. The retained CC BY terms allow adaptation and commercial distribution
with the credits, notices and license links recorded here. Copies of the exact
CC BY 2.0, CC BY 3.0 and CC0 1.0 legal texts are also shipped in `licenses/`.
Keep the corresponding source record and notices with any PNG redistributed
on its own; the credit is not embedded visibly in the image.

The package's SPDX expression lists Apache-2.0, the retained MIT notice and
the three image licenses together using `AND`. This describes all material in
the wheel/sdist, as required by the
[Python distribution metadata specification](https://packaging.python.org/en/latest/specifications/core-metadata/#license-expression);
it does not relicense the photographs or the Filegnos software. Separately
installed dependencies are documented in `licenses/DEPENDENCIES.txt` and are
not part of that expression.
