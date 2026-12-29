"""Path-specific source context, derived only from the saved checkpoint."""

from __future__ import annotations

import os

from . import engines


_VENV = {".venv", "venv", ".virtualenv", ".virtualenvs"}
_CACHE = {".cache", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
          ".npm", ".pnpm-store", ".yarn-cache"}
_DEPENDENCY = {"node_modules", "site-packages", "dist-packages", "vendor"}
_CARGO_SOURCE = os.sep + os.path.join(".cargo", "registry", "src")
_UV_CACHE = os.sep + os.path.join("cache", "uv")


def dependency_directory(path, name):
    return name in _DEPENDENCY or (name == "src" and path.lower().endswith(_CARGO_SOURCE))


def cache_directory(path, name):
    return name in _CACHE or (name.startswith("archive-v") and name.removeprefix("archive-v").isdigit()
                              and os.path.dirname(path).lower().endswith(_UV_CACHE))


class CodeContext:
    """Resolve each visited directory once per query, independently of inode."""

    def __init__(self, db):
        self.db = db
        self.directories = {None: dict(repository=None, manifest=None, venv=False,
                                       cache=False, dependency=False)}

    def directory(self, path):
        pending = []
        while path not in self.directories:
            row = self.db.execute("""
                SELECT d.path, d.parent, d.name, d.category,
                       MIN(CASE WHEN json_extract(m.quick,'$.category')='manifest'
                                THEN m.path END) AS manifest,
                       MAX(lower(m.name)='pyvenv.cfg') AS venv
                FROM nodes d LEFT JOIN nodes m ON m.parent=d.path AND m.kind='file'
                    AND (m.category='manifest' OR lower(m.name)='pyvenv.cfg')
                WHERE d.path=? GROUP BY d.path""", (path,)).fetchone()
            if not row:
                path = None
                break
            pending.append(row)
            path = row["parent"]
        context = self.directories[path]
        for directory in reversed(pending):
            name = directory["name"].lower()
            context = dict(
                repository=directory["path"] if directory["category"] == "repository"
                else context["repository"],
                manifest=directory["manifest"] or context["manifest"],
                venv=context["venv"] or name in _VENV or bool(directory["venv"]),
                cache=context["cache"] or cache_directory(directory["path"], name),
                dependency=context["dependency"] or dependency_directory(directory["path"], name),
            )
            self.directories[directory["path"]] = context
        return context

    def for_node(self, row):
        return self.directory(row["path"] if row["kind"] == "directory" else row["parent"])

    def annotate(self, node):
        node.update(self.for_node(node))
        quick = node["quick"]
        node["language"] = quick["format"] if quick["category"] == "source" else None
        engine = engines.context(self.db, node)
        if engine:
            node["engine_context"] = engine
        if node["category"] in {"model", "model_candidate"}:
            node["model_identity"] = engines.model_identity(self.db, node)
        return node


def _count(summary, row):
    summary["matches"] += 1
    if row["language"] is None:
        return
    summary["sources"] += 1
    if row["language"] != "python":
        return
    ast = summary["ast"]
    ast["eligible"] += 1
    if row["semantic_status"] != "ready":
        ast[row["semantic_status"]] += 1
    elif row["parsed"]:
        ast["parsed"] += 1
        ast["truncated"] += bool(row["truncated"])
        ast["symbols"] += row["symbols"]
        ast["relations"] += row["relations"]


def _model_key(index, row):
    """Resolve names from the same checkpoint evidence as get(), including store links."""
    node = index._row(row)
    name = engines.model_identity(index.db, node)["display_name"]
    digest = node["details"].get("metadata", {}).get("comparison", {}).get("sha256")
    if node["semantic_status"] in {"pending", "stale"}:
        digest = None
    return name.casefold(), digest or "~", node["path"]


def search(index, query, category, limit, offset, language, summary, model_order=False, **filters):
    """Filter before paging, counting paths rather than distinct files."""
    for key in ("venv", "cache", "dependency"):
        if filters[key] is not None and type(filters[key]) is not bool:
            raise ValueError(f"{key} must be a boolean")
    if type(summary) is not bool:
        raise ValueError("summary must be a boolean")
    if type(model_order) is not bool or (model_order and category not in {"model", "model_candidate"}):
        raise ValueError("model_order must be a boolean and requires category model or model_candidate")
    filters = {key: value for key, value in filters.items() if value is not None}
    context = CodeContext(index.db)
    conditions, params = [], []
    if query:
        conditions.append("instr(lower(path),lower(?))>0")
        params.append(query)
    if category is not None:
        conditions.append("category=?")
        params.append(category)
    if language is not None:
        if not isinstance(language, str) or not language:
            raise ValueError("language must be a nonempty string")
        conditions.append("json_extract(quick,'$.category')='source' AND json_extract(quick,'$.format')=?")
        params.append(language.lower())
    # Restrict the candidate set before testing exact membership (nested
    # repositories and projects override their parents). No LIKE wildcards.
    for key in ("repository", "manifest"):
        if key in filters:
            directory = filters[key] if key == "repository" else os.path.dirname(filters[key])
            prefix = os.path.join(directory, "")
            conditions.append("(path=? OR (path>=? AND path<?))")
            # Increment the final separator for an exclusive BINARY upper bound.
            after_prefix = prefix[:-1] + chr(ord(os.sep) + 1)
            params.extend((directory, prefix, after_prefix))
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    order = "" if model_order else " ORDER BY tree_size DESC,path"
    if not filters and not summary and not model_order:
        rows = index.db.execute("SELECT * FROM nodes" + where + order + " LIMIT ? OFFSET ?",
                                (*params, limit, offset))
        return [context.annotate(index._row(row)) for row in rows]

    # The full set may contain millions of entries. Keep bodies and complete
    # symbol lists out of the sort, and fetch full rows only for the page.
    fields = "path,parent,kind"
    if model_order or summary:
        fields += ",semantic_status"
    if model_order:
        fields += ",root,category,format,quick,evidence,details"
    if summary:
        fields += """,
            CASE WHEN json_extract(quick,'$.category')='source'
                 THEN json_extract(quick,'$.format') END AS language,
            json_extract(details,'$.metadata.parser')='python-ast' AS parsed,
            json_extract(details,'$.metadata.truncated') AS truncated,
            json_array_length(details,'$.symbols') AS symbols,
            json_array_length(details,'$.relations') AS relations"""
    counts = dict(matches=0, sources=0, ast=dict(eligible=0, parsed=0, truncated=0,
                  symbols=0, relations=0, pending=0, stale=0, skipped=0, error=0))
    nodes = []
    model_keys = []
    for row in index.db.execute("SELECT " + fields + " FROM nodes" + where + order, params):
        if filters:
            actual = context.for_node(row)
            if any(actual[key] != value for key, value in filters.items()):
                continue
        if summary:
            _count(counts, row)
        if model_order:
            model_keys.append(_model_key(index, row))
        elif offset:
            offset -= 1
        elif len(nodes) < limit:
            full = index.db.execute("SELECT * FROM nodes WHERE path=?", (row["path"],)).fetchone()
            nodes.append(context.annotate(index._row(full)))
            if len(nodes) == limit and not summary:
                break
    if model_order:
        model_keys.sort()
        for _, _, path in model_keys[offset:offset + limit]:
            full = index.db.execute("SELECT * FROM nodes WHERE path=?", (path,)).fetchone()
            nodes.append(context.annotate(index._row(full)))
    return dict(nodes=nodes, summary=counts) if summary else nodes
