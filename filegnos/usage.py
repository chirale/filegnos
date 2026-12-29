"""Disk accounting over regular files in one saved subtree."""

from itertools import groupby
import json
import os

METRICS = ("logical-paths", "logical-unique", "allocated-unique")


def _prefix(path):
    return path if path.endswith(os.sep) else path + os.sep


def coverage(path, errors, kind, generation):
    """Include gaps within this branch and unreadable ancestors of saved rows."""
    prefix = _prefix(path)
    gaps = []
    for gap in errors:
        if gap["path"] == path or gap["path"].startswith(prefix):
            gaps.append(gap)
        elif path.startswith(_prefix(gap["path"])):
            # A shallow pass observed direct files. Later scans can also
            # refresh individual branches below the still-partial parent.
            if gap.get("shallow") and (generation > gap["generation"] or
                                       generation == gap["generation"] and kind != "directory"):
                continue
            gaps.append(gap)
    return dict(coverage_complete=not gaps, gap_count=len(gaps),
                inaccessible=any(not e.get("shallow") and
                                 (e["path"] == path or path.startswith(_prefix(e["path"])))
                                 for e in gaps)), gaps


def _identity(row):
    if row["dev"] in (None, "") or row["ino"] in (None, "", "0"):
        return (row["path"],)
    return row["dev"], row["ino"]


def _owner(row):
    category = row["category"]
    if category in {"model", "model_candidate", "inference_engine_candidate"}:
        priority = 0
    elif category in {"manifest", "source"}:
        priority = 1
    elif category in {"file", None}:
        priority = 3
    else:
        priority = 2
    return priority, row["path"]


def _branch(path, kind, generation):
    return dict(path=path, kind=kind, generation=generation, bytes=0, shared_bytes=0, counted_files=0,
                unknown_identities=0, unavailable_blocks=0, inconsistent_identities=0)


def aggregate(db, path, metric, limit=None, offset=0, *, children_only=False):
    """Group before pagination. Keep at most one inode group and the requested aliases."""
    if metric not in METRICS:
        raise ValueError(f"Unknown metric, choose from {', '.join(METRICS)}")
    checkpoint = db.execute("""SELECT n.kind, n.generation AS observed, r.generation, r.errors, r.stats
        FROM nodes n JOIN roots r ON r.path=n.root WHERE n.path=?""", (path,)).fetchone()
    if checkpoint is None:
        raise ValueError("Path is not indexed")
    errors = json.loads(checkpoint["errors"])
    scope, gaps = coverage(path, errors, checkpoint["kind"], checkpoint["observed"])
    prefix = _prefix(path)
    branches = {r[0]: _branch(*r) for r in db.execute(
        "SELECT path,kind,generation FROM nodes WHERE parent=?", (path,))}
    categories, aliases = {}, []
    file_paths = unknown = missing = shared = alias_count = inconsistent = 0
    # A binary prefix range keeps LIKE wildcards in filenames literal. Avoid
    # transferring details/quick JSON for every file of a large checkpoint.
    if checkpoint["kind"] == "directory":
        condition, args = "path>=? AND path<?", (prefix, prefix[:-1] + chr(ord(os.sep) + 1))
    else:
        condition, args = "path=?", (path,)
    rows = db.execute(f"""SELECT path,dev,ino,category,size,allocated FROM nodes
        WHERE kind='file' AND {condition} ORDER BY dev,ino,path""", args)

    def branch_name(row):
        return prefix + row["path"][len(prefix):].split(os.sep, 1)[0]

    for identity, items in groupby(rows, _identity):
        group = list(items)
        file_paths += len(group)
        unidentified = len(identity) == 1
        unknown += unidentified
        owner = min(group, key=_owner) if len(group) > 1 else group[0]
        logical, allocated = owner["size"], owner["allocated"]
        if len(group) > 1:
            names = {branch_name(row) for row in group}
            # A targeted scan can observe different versions via different
            # names. Match status()'s MAX convention, marking the uncertainty.
            if any((row["size"], row["allocated"]) != (logical, allocated) for row in group):
                inconsistent += 1
                for name in names:
                    branches[name]["inconsistent_identities"] += 1
                logical = max(row["size"] for row in group)
                allocated = max((row["allocated"] for row in group if row["allocated"] is not None),
                                default=None)
            if len(names) > 1:
                amount = allocated if metric == "allocated-unique" else logical
                shared += amount or 0
                for name in names:
                    branches[name]["shared_bytes"] += amount or 0
            for row in group:
                if row is owner:
                    continue
                if not children_only and alias_count >= offset and (limit is None or len(aliases) < limit):
                    aliases.append(dict(owner=owner["path"], path=row["path"],
                                        category=row["category"], owner_category=owner["category"]))
                alias_count += 1
        for row in group if metric == "logical-paths" else (owner,):
            unavailable = (row["allocated"] if metric == "logical-paths" else allocated) is None
            missing += unavailable
            amount = row["size"] if metric == "logical-paths" else logical
            if metric == "allocated-unique":
                amount = allocated or 0
            category = categories.setdefault(row["category"], {"bytes": 0, "files": 0})
            category["bytes"] += amount
            category["files"] += 1
            if row["path"] != path:
                branch = branches[branch_name(row)]
                branch["bytes"] += amount
                branch["counted_files"] += 1
                branch["unknown_identities"] += unidentified
                branch["unavailable_blocks"] += unavailable

    ordered = sorted(branches.values(), key=lambda b: (-b["bytes"], b["path"]))
    end = offset + limit if limit is not None else None
    page = ordered[offset:end]
    for branch in page:
        branch.update(coverage(branch["path"], gaps, branch.pop("kind"), branch.pop("generation"))[0])
    if children_only:
        return page
    sizes_known = not ((metric != "logical-paths" and (unknown or inconsistent)) or
                       (metric == "allocated-unique" and missing))
    return dict(path=path, generation=checkpoint["generation"], metric=metric,
                population="regular_files", file_paths=file_paths,
                counted_files=sum(c["files"] for c in categories.values()),
                total_bytes=sum(c["bytes"] for c in categories.values()),
                categories=categories, shared_bytes=shared, unknown_identities=unknown,
                inconsistent_identities=inconsistent,
                unavailable_blocks=missing, measurement_complete=sizes_known,
                exclusions=json.loads(checkpoint["stats"]).get("exclusions", {}),
                branches=page, branch_count=len(branches), aliases=aliases, alias_count=alias_count,
                gaps=gaps[offset:end], **scope,
                truncated=bool(offset or end is not None and
                               max(len(branches), alias_count, len(gaps)) > end))
