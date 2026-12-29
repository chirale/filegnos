"""Static command identities shared by metadata scans and saved-index queries."""

from pathlib import Path


# A name suggests a role. It says nothing about supported models or whether
# this particular installation can be run by the caller.
_PROGRAMS = {
    "ds4-server": ("dwarfstar", "server"),
    "ds4": ("dwarfstar", "cli"),
    "ds4-agent": ("dwarfstar", "agent"),
    "dwarfstar": ("dwarfstar", "cli"),
    "omlx": ("omlx", "server"),
    "omlx-cli": ("omlx", "server"),
    "unsloth": ("unsloth", "server"),
    "opencode": ("opencode", "client"),
    "ollama": ("ollama", "cli"),
    "llama-server": ("llama.cpp", "server"),
    "llama-cli": ("llama.cpp", "cli"),
    "vllm": ("vllm", "cli"),
    "mlx_lm": ("mlx_lm", "cli"),
    "mlx_lm.chat": ("mlx_lm", "cli"),
    "mlx_lm.generate": ("mlx_lm", "cli"),
    "mlx_lm.server": ("mlx_lm", "server"),
    "mlx_lm.server_v2": ("mlx_lm", "server"),
    # Inco's local Apple-silicon runtime: https://github.com/incoai/splash
    "splash": ("splash", "cli"),
}
PROGRAM_NAMES = tuple(_PROGRAMS)
FILENAMES = tuple(name + suffix for name in PROGRAM_NAMES for suffix in ("", ".exe"))
_ENGINE_NAMES = frozenset(family for family, _ in _PROGRAMS.values())


def identify(path):
    """Match complete names, preserving dotted commands and macOS app roles."""
    path = Path(path)
    name = path.name.lower().removesuffix(".exe")
    if (name == "omlx" and path.parent.name.lower() == "macos"
            and path.parent.parent.name.lower() == "contents"
            and path.parent.parent.parent.suffix.lower() == ".app"):
        return "omlx", "gui"
    return _PROGRAMS.get(name)


def is_engine(path):
    """Associated clients, helpers and ambiguous names do not identify a runtime."""
    command = identify(path)
    return command is not None and command[1] in {"cli", "server"}


def names_for(engine):
    return tuple(name for name, (family, _) in _PROGRAMS.items() if family == engine)


def package_engine(name):
    """Only explicit package names, including OpenCode's per-platform npm packages."""
    if not isinstance(name, str) or len(name) > 256:
        return None
    name = name.lower().replace("-", "_")
    if name in {"opencode_ai", "@opencode/cli"} or name.startswith("@opencode/cli_"):
        return "opencode"
    return name if name in _ENGINE_NAMES else None


def legacy_candidates(search):
    """Adapt API v1 search results when a running service predates engines.

    The caller provides a paginated search iterator yielding (Path, node).
    Keep these narrow queries frozen to the old classifier's blind spots.
    New integrations should use Index.engines or the corresponding RPC.
    """
    seen = set()
    filters = [("", "inference_engine_candidate")]
    filters.extend((query, category)
                   for query in ("ds4", "omlx", "opencode", "unsloth", "mlx_lm.", "splash")
                   for category in ("program_candidate", "program"))
    for query, category in filters:
        for path, node in search(query, category=category):
            if path in seen or node.get("kind") != "file":
                continue
            command = identify(path)
            if command:
                seen.add(path)
                engine, role = command
                yield path, dict(node, engine=engine, role=role, runtime_compatibility="unknown")
