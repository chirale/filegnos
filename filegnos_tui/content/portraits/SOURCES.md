# Portrait photograph sources

Source files acquired on 2026-12-29. The seven `-original` files retain the formats, resolution and embedded metadata supplied by their sources; only their filenames have changed. This suffix denotes the downloaded source version, which may already contain the edits described below. Statements about no further changes in the source records refer only to these originals, not to the separate Filegnos PNG adaptations.

The originals are archived outside the checkout in `~/Documents/filegnos-original` and are not bundled with Filegnos. Their SHA-256 values were verified before and after the move. The filenames listed below identify those archived originals; only six adapted PNGs are packaged for the TUI. The Turing source and adaptation are excluded pending rights clarification.

The machine-readable [portrait source registry](../portrait-sources.json) records the source titles, author credits, notices, exact license versions, links, original dimensions and SHA-256 identifiers. Its provenance follows the supplied `immagini-pubbliche-filegnos.md` record and the linked source declarations; it is not an independent rights-chain determination.

The photographs have their own copyright status and licenses; the project's Apache-2.0 license does not replace them. The CC BY photographs permit commercial use and adaptation, with attribution and the other terms of the linked licenses. They contain no NonCommercial, ShareAlike or NoDerivatives clause. Preserve the supplied copyright and license notices and describe any further changes when redistributing adaptations. This record does not provide a model release or clear personality/privacy rights.

## hinton-original.jpg

**RCZ_1307**, 28 June 2023; Commons crop titled **Geoffrey Hinton - Collision 2023 - Centre Stage RCZ 1307 (cropped)**. Ramsey Cardy / Collision via Sportsfile, **©SPORTSFILE**. [CC BY 2.0 Generic](https://creativecommons.org/licenses/by/2.0/).

[Flickr source](https://www.flickr.com/photos/collisionconf/53008235332/) · [Commons file and license](https://commons.wikimedia.org/wiki/File:Geoffrey_Hinton_-_Collision_2023_-_Centre_Stage_RCZ_1307_(cropped).jpg).

Existing Commons edits: cropped by PascalHD; subsequently rotated and recropped by WikiPedant. No further changes.

## Excluded source: turing-original.jpg

**Alan Turing (1951)**, 29 March 1951. Credited to the Elliott & Fry studio. [Commons file and public-domain rationale](https://commons.wikimedia.org/wiki/File:Alan_Turing_(1951).jpg) · [Computer History Museum source](https://www.computerhistory.org/timeline/1949/).

Commons marks this photograph as public domain, but the [National Portrait Gallery](https://www.npg.org.uk/collections/search/use-this-image/?mkey=mw165875) asserts rights for the portrait and offers a free CC BY-NC-ND license. That claim does not automatically invalidate Commons or impose the museum's download terms on the acquired scan. The conflict is unresolved, so this source is not approved for distribution in Filegnos. Its adaptation and historical provenance are archived outside the checkout in `~/Documents/filegnos-original/review-pending`; `turing.png` is explicitly excluded from packaging. Turing's biography uses its existing text illustration.

## mccarthy-original.jpg

**Professor "Uncle John" McCarthy discusses LISP**, Stanford, 13 May 2006. **null0 / Roland Dobbins**. [CC BY 2.0 Generic](https://creativecommons.org/licenses/by/2.0/).

[Flickr source](https://www.flickr.com/photos/null0/272020300/) · [Commons file and license](https://commons.wikimedia.org/wiki/File:John_McCarthy_(computer_scientist)_Stanford_2006_(272020300).jpg). No changes.

## lecun-original.jpg

**By Yann LeCun, VP & Chief AI Scientist, Facebook**, EPFL, 5 October 2018. **EPFL - Alain Herzog**.

[EPFL source and license declaration](https://mediatheque.epfl.ch/en/media/d871a5f3-78b5-48dd-8a2a-91529d546495/) explicitly states **CC0 Licence**. [CC0 1.0 terms](https://creativecommons.org/publicdomain/zero/1.0/). Attribution is not a condition of CC0; the credit is retained for provenance. No changes.

## bengio-original.jpg

**Yoshua Bengio at Berlin Science Week 2026**, 6 November 2026. **Emilie Mennesson**. [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).

[Commons source and CC0 declaration](https://commons.wikimedia.org/wiki/File:Yoshua_Bengio_at_Berlin_Science_Week_2026.jpg). Attribution is not required by CC0. The source description also mentions Berlin Digital Summit; this record does not resolve that naming discrepancy. No changes.

## fei-original.jpg

**AI for GOOD Global Summit**, 8 June 2017; Commons crop titled **Fei-Fei Li at AI for Good 2017**. **ITU Pictures, © ITU/R.Farrell**. [CC BY 2.0 Generic](https://creativecommons.org/licenses/by/2.0/).

[Flickr source](https://www.flickr.com/photos/itupictures/35011409612/) · [Commons file and license](https://commons.wikimedia.org/wiki/File:Fei-Fei_Li_at_AI_for_Good_2017.jpg). Existing Commons crop by AT, 21 May 2021. No further changes.

## sanfilippo-original.png

**Salvatore Sanfilippo**, 2 July 2015. **dotconferences**. [CC BY 3.0 Unported](https://creativecommons.org/licenses/by/3.0/).

[Source video](https://www.youtube.com/watch?v=GRuFG7QVvCY) · [Commons still and license](https://commons.wikimedia.org/wiki/File:Salvatore_Sanfilippo.png). An already extracted still image was downloaded from Commons; no video or audio was acquired. No further changes.

## Missing subject and application usage

The TUI uses six adaptations: `hinton.png`, `mccarthy.png`, `lecun.png`, `bengio.png`, `fei.png` and `sanfilippo.png`. Each is an AI-assisted pixel-art adaptation of its corresponding `-original` file, with a square crop, grayscale conversion, ordered dithering and background simplification. The Sanfilippo adaptation is shared by his biography and the DwarfStar engine article.

Captions give brief English context and all six photographs use a trailing asterisk, referring to the full **\* Image copyright** section at the bottom of the article, after other content and related reading. That section preserves the source title, author, supplied copyright notice, source links, exact license or dedication, earlier source edits, source notes and the Filegnos adaptation steps. It accompanies every article using the same photograph. CC BY licenses and CC0 dedications remain distinct in the footer; rights labels do not appear in captions. The LeCun and Bengio CC0 sources retain provenance credits without implying an attribution obligation.

These photo credits are attached only when the corresponding PNG is present in the package. Missing images can use the existing text portraits without claiming that the photograph is being displayed. The remaining concept and team cards use text illustrations; no photographic license or public-domain status is assigned to them.

The caption's asterisk is clickable and jumps directly to the current article's image credits. Focusing the caption with Tab and pressing Enter performs the same navigation, in native-image and Unicode display modes.

No photograph of Georgi Gerganov was acquired because a compatible license was not verified. Both his biography and the llama.cpp article remain available as text, with no PNG or text portrait. The previous generated PNGs were archived outside the repository and are not restored, used by these cards or covered by the photograph licenses above.
