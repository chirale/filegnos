"""Browse source ownership and installed code from a single saved checkpoint."""

import json
import os

from .code_context import _VENV, cache_directory, dependency_directory


KINDS = ("git", "application", "dependency", "venv", "cache", "loose")


class _Owners:
    """Resolve each source directory once, without a query for every parent."""

    def __init__(self, db):
        self.repositories = {row[0] for row in db.execute(
            "SELECT path FROM nodes WHERE category='repository' AND kind='directory'")}
        self.environments = set()
        self.manifests = {}
        # Match CodeContext's marker rules and lexical manifest tie-breaker.
        # An enriched Ollama manifest is not a project boundary.
        for parent, path, name, category, metadata in db.execute("""
                SELECT parent, path, lower(name), json_extract(quick,'$.category'),
                       CASE WHEN semantic_status='ready'
                            THEN json_extract(details,'$.metadata') END
                FROM nodes WHERE kind='file' AND (category='manifest' OR lower(name)='pyvenv.cfg')
                ORDER BY parent,path"""):
            if name == "pyvenv.cfg":
                self.environments.add(parent)
            if category == "manifest":
                # Decode the object in Python so malformed Unicode in a saved
                # package name cannot break SQLite's UTF-8 conversion.
                title = json.loads(metadata).get("project_name") if metadata else None
                self.manifests.setdefault(parent, (path, title or os.path.basename(parent) or parent))
        self.directories = {None: dict(repository=None, manifest=None, application=None,
                                       dependency=False, venv=False, cache=False)}

    def resolve(self, directory, root):
        pending = []
        while directory not in self.directories:
            pending.append(directory)
            parent = os.path.dirname(directory)
            directory = None if directory in (root, parent) else parent
        owner = self.directories[directory]
        for path in reversed(pending):
            name = os.path.basename(path).lower()
            dependency = owner["dependency"] or dependency_directory(path, name)
            venv = owner["venv"] or name in _VENV or path in self.environments
            cache = owner["cache"] or cache_directory(path, name)
            repository = owner["repository"]
            manifest, application = owner["manifest"], owner["application"]
            if path in self.repositories:
                # A nested checkout does not belong to an outer application.
                repository, manifest, application = path, None, None
            if not (cache or dependency or venv) and path in self.manifests:
                manifest, application = self.manifests[path]
            kind = ("cache" if cache else "dependency" if dependency else "venv" if venv
                    else "git" if repository else "application" if manifest else "loose")
            # Start a new group when ownership or an environment flag changes.
            # Split otherwise unclassified sources by the first branch of each root.
            if (path == root or repository != owner["repository"] or manifest != owner["manifest"]
                    or dependency != owner["dependency"] or venv != owner["venv"] or cache != owner["cache"]
                    or (kind == "loose" and os.path.dirname(path) == root)):
                owner = dict(group=path, path=path, repository=repository, manifest=manifest,
                             application=application, dependency=dependency, venv=venv,
                             cache=cache, kind=kind, files=0, bytes=0)
            self.directories[path] = owner
        return owner


def _members(db, owners, group, limit, offset):
    # Prefix restriction is only a prefilter. Nested projects and installed
    # packages must be removed before counting matches or applying the offset.
    prefix = os.path.join(group, "")
    end = prefix[:-1] + chr(ord(os.sep) + 1)
    matches, nodes = 0, []
    for row in db.execute("""
            SELECT path, parent, root, name, kind, category, size, format, semantic_status
            FROM nodes WHERE category='source' AND path>=? AND path<?
            ORDER BY size DESC,path""", (prefix, end)):
        owner = owners.resolve(row["parent"], row["root"])
        if owner["group"] != group:
            continue
        if offset <= matches < offset + limit:
            nodes.append(dict(row, language=row["format"], repository=owner["repository"],
                              manifest=owner["manifest"], application=owner["application"],
                              dependency=owner["dependency"], venv=owner["venv"], cache=owner["cache"]))
        matches += 1
    return dict(nodes=nodes, summary=dict(matches=matches))


def browse(db, limit, offset, kind=None, group=None):
    if kind is not None and kind not in KINDS:
        raise ValueError("Invalid source kind")
    if group is not None and (not isinstance(group, str) or not group or kind is not None):
        raise ValueError("Expected a nonempty source group without a kind filter")
    owners = _Owners(db)
    if group is not None:
        return _members(db, owners, group, limit, offset)

    # Aggregate compact path observations first, not complete nodes or ASTs.
    groups = {}
    by_kind = dict.fromkeys(KINDS, 0)
    for root, parent, count, size in db.execute("""
            SELECT root,parent,count(*),sum(size) FROM nodes
            WHERE category='source' GROUP BY parent"""):
        owner = owners.resolve(parent, root)
        owner["files"] += count
        owner["bytes"] += size
        groups[owner["group"]] = owner
        by_kind[owner["kind"]] += count
    # Keep a repository's applications together, largest codebases first.
    repository_bytes = {}
    for g in groups.values():
        if g["kind"] == "git":
            repo = g["repository"]
            repository_bytes[repo] = repository_bytes.get(repo, 0) + g["bytes"]
    visible = [g for g in groups.values() if kind is None or g["kind"] == kind]
    visible.sort(key=lambda g: (KINDS.index(g["kind"]),
                                -repository_bytes[g["repository"]] if g["kind"] == "git" else -g["bytes"],
                                g["repository"] or "", g["path"]))
    summary = dict(groups=len(visible), files=sum(by_kind.values()), by_kind=by_kind,
                   bytes=sum(g["bytes"] for g in groups.values()),
                   repositories=len({g["repository"] for g in groups.values() if g["repository"]}),
                   applications=len({g["manifest"] for g in groups.values() if g["manifest"]}))
    return dict(groups=visible[offset:offset + limit], summary=summary)
