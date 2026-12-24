"""Entry point: GUI by default, `--cli` for headless search."""

from __future__ import annotations

import argparse
import sys

from .filetypes import CATEGORIES, parse_types
from .search import _WS, SearchOptions, SearchStats, search


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="file-search", description="Search keywords in many file types (read-only)."
    )
    p.add_argument("--cli", action="store_true", help="headless mode (no window)")
    p.add_argument("folder", nargs="?", help="folder to search (with --cli)")
    p.add_argument("keywords", nargs="*", help="keywords (with --cli)")
    p.add_argument("--case-sensitive", action="store_true")
    p.add_argument("--whole-word", action="store_true")
    p.add_argument("--regex", action="store_true", help="treat keywords as regular expressions")
    p.add_argument(
        "--all-keywords", action="store_true", help="only files containing every keyword"
    )
    p.add_argument("--include-hidden", action="store_true")
    p.add_argument(
        "--max-size-mb",
        type=float,
        default=50,
        help="largest file, or archive member, to read (default 50)",
    )
    p.add_argument(
        "--types",
        metavar="LIST",
        help="comma-separated file types to search, default all. Keys: "
        + ", ".join(f"{k} ({v})" for k, v in CATEGORIES.items())
        + ". Archives are only opened if 'archive' is listed; their members are filtered too.",
    )
    return p


def run_cli(args: argparse.Namespace, out=None, err=None) -> int:
    out = out or sys.stdout
    err = err or sys.stderr
    if not args.folder or not args.keywords:
        print("error: --cli needs a folder and at least one keyword", file=err)
        return 2
    try:
        types = parse_types(args.types) if args.types else None
    except ValueError as exc:
        print(f"error: {exc}", file=err)
        return 2
    opts = SearchOptions(
        case_sensitive=args.case_sensitive,
        whole_word=args.whole_word,
        regex=args.regex,
        all_keywords=args.all_keywords,
        include_hidden=args.include_hidden,
        max_size_mb=args.max_size_mb,
        types=types,
    )
    stats = SearchStats()
    try:
        for r in search(args.folder, args.keywords, opts, stats=stats):
            path, loc = r.path.translate(_WS), r.location.translate(_WS)
            print(f"{path}\t{loc}\t[{', '.join(r.keywords)}]\t{r.snippet}", file=out)
    except ValueError as exc:
        print(f"error: {exc}", file=err)
        return 2
    filtered = f", {stats.filtered_out} filtered out" if stats.filtered_out else ""
    print(
        f"-- {stats.files_scanned} files scanned, {stats.hits} hits, "
        f"{len(stats.skipped)} skipped{filtered}",
        file=err,
    )
    for path, reason in stats.skipped:
        print(f"-- {reason}: {path}", file=err)
    if stats.truncated:
        print("-- stopped at the result limit", file=err)
    return 0 if stats.hits else 1


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cli:
        return run_cli(args)
    try:
        from .gui import run_gui
    except ImportError as exc:  # Qt missing
        print(
            f"error: cannot start the window ({exc}). Use `uv run file-search`, or --cli.",
            file=sys.stderr,
        )
        return 2
    run_gui(args.folder)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
