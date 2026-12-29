"""Offline articles and project Markdown, independent of the index and UI."""

from __future__ import annotations

from dataclasses import dataclass, replace
from importlib.resources import files
import json
from pathlib import Path
import posixpath
import re
from urllib.parse import unquote, urlsplit


@dataclass(frozen=True)
class ImageCredit:
    """One offline field, optionally accompanied by a source address."""

    label: str
    value: str
    url: str = ""


@dataclass(frozen=True)
class Article:
    id: str
    title: str
    section: str
    summary: str
    body: str
    portrait: str = ""
    related: tuple[str, ...] = ()
    source: str = ""
    portrait_image: str = ""
    portrait_caption: str = ""
    portrait_copyright: tuple[ImageCredit, ...] = ()
    producer: str = ""
    portrait_generation: tuple[ImageCredit, ...] = ()
    image_kind: str = ""

    @property
    def search_text(self) -> str:
        return f"{self.title} {self.section} {self.summary} {self.producer} {self.body}".casefold()


def engine_article_id(engine: str) -> str:
    """Translate a command family into its exact bundled dossier ID."""
    slug = engine.strip().casefold().replace("_", "-").replace(".", "-") if isinstance(engine, str) else ""
    return "engines/" + slug if slug else ""


def producer_for(row: dict, article_by_id: dict[str, Article]) -> tuple[str, str]:
    """Distinguish indexed package credits from the Library's project attribution."""
    producer = row.get("producer")
    if isinstance(producer, str) and producer.strip().casefold() not in {"", "unknown", "—"}:
        return producer.strip(), "Metadata"
    article = article_by_id.get(engine_article_id(row.get("engine", "")))
    if article and article.producer:
        return article.producer, "Library"
    return "—", "—"


_MAX_DOCUMENT_BYTES = 2 * 1024 * 1024
_MAX_DOCUMENTS = 100
_PORTRAIT_KEY = re.compile(r"[a-z0-9][a-z0-9_-]*\Z", re.ASCII)

_INLINE_LINK = re.compile(
    r'(?<!!)\[[^\]\n]*\]\(\s*(?:<(?P<angle>[^>\n]+)>|(?P<bare>[^\s)\n]+))'
    r'(?:\s+"[^"\n]*"|\s+\'[^\'\n]*\')?\s*\)'
)
_REFERENCE_LINK = re.compile(r'^\s{0,3}\[[^\]\n]+\]:\s*(?:<(?P<angle>[^>\n]+)>|(?P<bare>\S+))')


def _article_links(article: Article, titles: dict[str, str]) -> Article:
    """Resolve available Markdown destinations without guessing by basename."""
    def rewrite(match):
        group = "angle" if match.group("angle") is not None else "bare"
        href = match.group(group)
        try:
            parsed = urlsplit(href)
        except ValueError:
            return match.group(0)
        if parsed.scheme or parsed.netloc or parsed.query or not parsed.path or parsed.path.startswith("/"):
            return match.group(0)
        path = unquote(parsed.path)
        target = posixpath.normpath(posixpath.join(posixpath.dirname(article.id), path))
        if target not in titles:
            return match.group(0)
        destination = "article:" + target
        if parsed.fragment:
            destination += "#" + parsed.fragment
        start, end = match.span(group)
        text = match.group(0)
        return text[:start - match.start()] + destination + text[end - match.start():]

    lines = []
    fence = ""
    fence_length = 0
    for line in article.body.splitlines(keepends=True):
        marker = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        if marker:
            if not fence:
                fence, fence_length = marker[1][0], len(marker[1])
            elif marker[1][0] == fence and len(marker[1]) >= fence_length:
                fence = ""
            lines.append(line)
        elif fence:
            lines.append(line)
        else:
            lines.append(_REFERENCE_LINK.sub(rewrite, _INLINE_LINK.sub(rewrite, line)))
    body = "".join(lines)
    related = [identifier for identifier in article.related if identifier in titles]
    if related:
        body = body.rstrip() + "\n\n## Continue reading\n\n"
        body += "\n".join(f"- [{titles[identifier]}](article:{identifier})" for identifier in related) + "\n"
    return replace(article, body=body)


def _document(name: str, body: str, source: str) -> Article:
    heading = re.search(r"^#\s+(.+)$", body, re.MULTILINE)
    title = heading.group(1).strip() if heading else Path(name).stem.replace("-", " ").title()
    identifier = "project/" + name.replace("\\", "/")
    return Article(identifier, title, "Project", name, body, source=source)


def _image_copyright(source: dict) -> tuple[ImageCredit, ...]:
    """Preserve the rights holder, exact terms and provenance outside the article."""
    status = source["rights_status"]
    license_url = source.get("license_url", "")
    labels = {"public-domain": "Public domain", "cc0": "CC0", "cc-by": "License"}
    rows = [ImageCredit("Original work", source["title"]), ImageCredit("Creator", source["author"])]
    if source.get("copyright_notice"):
        rows.append(ImageCredit("Copyright", source["copyright_notice"]))
    rows.append(ImageCredit(labels[status], source["license_name"], license_url))
    if status in {"cc-by", "cc0"}:
        rows.append(ImageCredit("Terms", "Legal text and disclaimer of warranties",
                                license_url.rstrip("/") + "/legalcode"))
    rows.extend(ImageCredit("Source", link["label"], link["url"]) for link in source["source_links"])
    for key, label in (("date", "Date"), ("source_edits", "Source edits"),
                       ("changes", "Adaptation"), ("source_notes", "Notes")):
        if source.get(key):
            rows.append(ImageCredit(label, source[key]))
    credit = ("Attribution is required by the source license." if status == "cc-by" else
              "Credit is retained for provenance. No attribution requirement is asserted.")
    rows.append(ImageCredit("Attribution", credit + " No endorsement by the creator or subject is implied."))
    return tuple(rows)


def _image_generation(source: dict, prompt: str) -> tuple[ImageCredit, ...]:
    rows = [
        ImageCredit("PNG", source["derivative_file"]),
        ImageCredit("Method", "ImageGen · photo-based pixel art" if prompt else
                    "Direct rendering of the source artwork · no generative model"),
        ImageCredit("Treatment", source["changes"]),
        ImageCredit("Original file", source["original_file"]),
        ImageCredit("Source SHA-256", source["original_sha256"]),
    ]
    if prompt:
        rows.append(ImageCredit("Prompt", prompt))
    return tuple(rows)


def _portrait_metadata(content, item: dict, sources: dict, prompts: dict) -> dict:
    """Resolve artwork and legacy text independently, without importing a decoder."""
    key = item.get("portrait")
    if not isinstance(key, str) or not _PORTRAIT_KEY.fullmatch(key):
        return {}
    fields = {}
    fallback = item.get("portrait_fallback", key)
    if isinstance(fallback, str) and _PORTRAIT_KEY.fullmatch(fallback):
        try:
            text = content.joinpath("portraits", fallback + ".txt").read_text(encoding="utf-8")
            fields["portrait"] = text.rstrip()
        except (OSError, UnicodeError):
            pass
    try:
        if not content.joinpath("portraits", key + ".png").is_file():
            return fields
    except OSError:
        return fields
    fields["portrait_image"] = f"content/portraits/{key}.png"
    source = sources.get(key)
    if source:
        fields.update(portrait_caption=source["caption"] + "*",
                      portrait_copyright=_image_copyright(source),
                      portrait_generation=_image_generation(source, prompts.get(key, "")),
                      image_kind=source.get("kind", "portrait"))
    elif isinstance(item.get("portrait_caption"), str):
        fields["portrait_caption"] = item["portrait_caption"]
    return fields


def _external_documents(directory: Path) -> list[Article]:
    """Only a chosen directory and its docs/ child, never a recursive walk."""
    root = directory.expanduser().resolve()
    if not root.is_dir():
        raise ValueError(f"Documentation directory does not exist: {directory}")
    candidates = sorted(root.glob("*.md"))
    docs = root / "docs"
    if docs.is_dir() and docs.resolve().is_relative_to(root):
        candidates.extend(sorted(docs.glob("*.md")))
    documents = []
    for path in candidates[:_MAX_DOCUMENTS]:
        resolved = path.resolve()
        if not resolved.is_relative_to(root) or not resolved.is_file():
            continue
        try:
            with resolved.open("rb") as stream:
                raw = stream.read(_MAX_DOCUMENT_BYTES + 1)
        except OSError:
            continue
        if len(raw) > _MAX_DOCUMENT_BYTES:
            continue
        name = path.relative_to(root).as_posix()
        documents.append(_document(name, raw.decode("utf-8-sig", errors="replace"),
                                   "Project documentation · " + name))
    return documents


def load_articles(docs_dir: Path | str | None = None) -> list[Article]:
    """Load the bundled gazette and project docs without connecting to anything.

    ``docs_dir`` replaces bundled project documents with Markdown from that
    directory (and its immediate ``docs`` child). Oversized, unreadable, and
    externally linked files are omitted. Curated articles always stay available.
    ``related`` entries are article IDs, suitable for client-side navigation.
    ``portrait_image`` is a package-relative path to an available bundled PNG;
    it never points into ``docs_dir`` or to a network location. Loading the
    library does not import an image decoder or inspect terminal capabilities.
    Credits and generation details are separate from searchable Markdown.
    Only the local image record contains source URLs and adaptation metadata.
    """
    content = files("filegnos_tui").joinpath("content")
    catalog = json.loads(content.joinpath("catalog.json").read_text(encoding="utf-8"))
    registry = content.joinpath("portrait-sources.json")
    sources = json.loads(registry.read_text(encoding="utf-8"))["sources"] if registry.is_file() else {}
    manifest = content.joinpath("portrait-prompts.json")
    prompts = {entry["name"]: entry["prompt"]
               for entry in json.loads(manifest.read_text(encoding="utf-8"))["assets"]} if manifest.is_file() else {}
    articles = []
    for item in catalog:
        articles.append(Article(
            id=item["id"], title=item["title"], section=item["section"],
            summary=item["summary"], producer=item.get("producer", ""),
            body=content.joinpath(item["file"]).read_text(encoding="utf-8"),
            related=tuple(item.get("related", ())),
            source=item.get("source", "Bundled Filegnos Gazette"),
            **_portrait_metadata(content, item, sources, prompts),
        ))
    if docs_dir is not None:
        articles.extend(_external_documents(Path(docs_dir)))
    else:
        project = content.joinpath("project")
        if project.is_dir():
            folders = [("", project)]
            nested = project.joinpath("docs")
            if nested.is_dir():
                folders.append(("docs/", nested))
            for prefix, folder in folders:
                for path in sorted(folder.iterdir(), key=lambda entry: entry.name.casefold()):
                    if path.name.lower().endswith(".md") and path.is_file():
                        name = prefix + path.name
                        articles.append(_document(name, path.read_text(encoding="utf-8"), "Bundled project documentation: " + name))
        else:
            checkout = Path(__file__).resolve().parents[1]
            if (checkout / "pyproject.toml").is_file() and (checkout / "filegnos").is_dir():
                articles.extend(_external_documents(checkout))
    titles = {article.id: article.title for article in articles}
    return [_article_links(article, titles) for article in articles]
