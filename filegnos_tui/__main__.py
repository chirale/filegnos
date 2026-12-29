"""Launch the standalone terminal client: python -m filegnos_tui."""

import argparse
from contextlib import nullcontext
import os
from pathlib import Path
import sys


def terminal_size():
    """Use the real viewport even when TERM=dumb makes Rich assume 80×25."""
    try:
        if sys.__stdout__ is not None and sys.__stdout__.isatty():
            size = os.get_terminal_size(sys.__stdout__.fileno())
            if size.columns > 0 and size.lines > 0:
                return size.columns, size.lines
    except (AttributeError, OSError, ValueError):
        pass
    return None


def main(argv=None, *, service=None):
    parser = argparse.ArgumentParser(
        prog="filegnos.sh" if service else None,
        description="Filegnos terminal atlas — browse the local index and scan directories with Ctrl+R",
        epilog=("Reuse the local service or start one for this session. "
                "--offline and --socket disable automatic startup.") if service else None)
    destination = parser.add_mutually_exclusive_group()
    destination.add_argument("path", nargs="?", help="Initially select this indexed path (as seen by the server)")
    destination.add_argument("--article", metavar="ID",
                             help="Open a Library article, e.g. engines/splash or project/README.md")
    parser.add_argument("--socket", type=Path, help="Socket endpoint (default: ~/.filegnos/run/index.sock)")
    parser.add_argument("--timeout", type=float, default=30.0, help="Per-request timeout in seconds (default: 30)")
    parser.add_argument("--docs", type=Path, help="Project checkout or Markdown directory for the library")
    parser.add_argument("--offline", action="store_true", help="Open the encyclopedia without connecting")
    parser.add_argument("--images", choices=("auto", "unicode", "sixel", "kitty"), default="auto",
                        help="Portrait display: detect terminal graphics or force a mode (default: auto)")
    args = parser.parse_args(argv)
    if not 0 < args.timeout <= 300:
        parser.error("--timeout must be greater than zero and at most 300 seconds")
    try:
        from .app import FilegnosApp
    except ModuleNotFoundError as exc:
        if exc.name not in {"textual", "rich"}:
            raise
        print('The TUI needs the optional interface dependencies. Install with: '
              'python -m pip install ".[tui]"', file=sys.stderr)
        return 2
    from filegnos_client import Client
    try:
        client = Client(args.socket, timeout=args.timeout)
        app = FilegnosApp(client, docs_dir=args.docs,
                          start_path=args.path, start_article=args.article, offline=args.offline)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    with service(client) if service and not args.offline and args.socket is None else nullcontext():
        _run(app, args.images)
    return 0


def _run(app, images):
    from .portraits import prepare_portraits
    # Query before Textual owns stdin. Help and argument errors never probe.
    app.portrait_backend = prepare_portraits(images)
    # A mismatched initial size can cause a resize/paint loop in Windows PTYs.
    # Reading console dimensions is local and sends no terminal escape queries.
    size = terminal_size()
    if size is None:
        app.run()
    else:
        app.run(size=size)


if __name__ == "__main__":
    raise SystemExit(main())
