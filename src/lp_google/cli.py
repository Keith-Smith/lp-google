from __future__ import annotations

import argparse
import threading
import webbrowser
from pathlib import Path

from .app import app
from .merger import apply_conflict_resolutions, merge_passwords
from .parsers import (
    decode_csv_bytes,
    export_google_csv,
    export_secure_notes_csv,
    parse_google_csv,
    parse_lastpass_csv,
)
from .reviewer import review_passwords


def _cmd_serve(args: argparse.Namespace) -> int:
    url = f"http://{args.host}:{args.port}"
    print(f"Starting LP-Google local web app at {url}")
    print("All processing stays 100% local in memory on your machine.")
    if not args.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    app.run(host=args.host, port=args.port, debug=args.reload, use_reloader=args.reload)
    return 0


def _cmd_merge(args: argparse.Namespace) -> int:
    lp_entries = []
    secure_notes = []
    if args.lastpass:
        lp_text = decode_csv_bytes(Path(args.lastpass).read_bytes())
        lp_entries, secure_notes = parse_lastpass_csv(
            lp_text, include_folder_in_note=args.include_folder
        )

    gg_entries = []
    if args.google:
        gg_text = decode_csv_bytes(Path(args.google).read_bytes())
        gg_entries = parse_google_csv(gg_text)

    if not lp_entries and not gg_entries:
        print("Error: No entries found in the provided input file(s).")
        return 1

    result = merge_passwords(
        google_entries=gg_entries,
        lastpass_entries=lp_entries,
        secure_notes=secure_notes,
    )
    final_entries = apply_conflict_resolutions(
        result.entries,
        result.conflicts,
        default_resolution=args.conflict_policy,
    )

    out_path = Path(args.output)
    out_path.write_text(export_google_csv(final_entries), encoding="utf-8")

    print(f"Google entries read:        {result.stats.google_total}")
    print(f"LastPass logins read:       {result.stats.lastpass_total}")
    print(f"LastPass Secure Notes:      {result.stats.lastpass_secure_notes}")
    print(f"Within-file dupes removed:  {result.stats.within_source_duplicates_removed}")
    print(f"Cross-file exact dupes:     {result.stats.exact_duplicates_removed}")
    print(f"Conflicts ({args.conflict_policy}): {result.stats.conflicts_count}")
    print(f"Final merged entries:       {len(final_entries)}")
    print(f"Wrote Google CSV to:        {out_path}")

    if args.notes_output and secure_notes:
        notes_path = Path(args.notes_output)
        notes_path.write_text(export_secure_notes_csv(secure_notes), encoding="utf-8")
        print(f"Wrote Secure Notes CSV to:  {notes_path}")

    if args.review:
        _print_review(final_entries)

    return 0


def _print_review(entries: list) -> None:
    report = review_passwords(entries)
    print("\n--- Password Review ---")
    print(f"Checked:      {report.total_checked}")
    print(f"Weak/short:   {report.weak_count}")
    print(f"Reused groups:{report.reused_groups_count} ({report.reused_entries_count} entries)")
    print(f"Missing pw:   {report.missing_count}")
    print(f"HTTP URLs:    {report.insecure_url_count}")


def _cmd_review(args: argparse.Namespace) -> int:
    text = decode_csv_bytes(Path(args.input).read_bytes())
    if args.format == "lastpass":
        entries, _ = parse_lastpass_csv(text)
    else:
        entries = parse_google_csv(text)
    _print_review(entries)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lp_google",
        description="Organize, deduplicate, merge, and review LastPass & Google Password CSVs.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    serve_p = sub.add_parser("serve", help="Start the local web application.")
    serve_p.add_argument("--host", default="127.0.0.1")
    serve_p.add_argument("--port", type=int, default=8000)
    serve_p.add_argument("--no-browser", action="store_true")
    serve_p.add_argument("--reload", action="store_true")
    serve_p.set_defaults(func=_cmd_serve)

    merge_p = sub.add_parser("merge", help="Merge LastPass and Google CSV files via CLI.")
    merge_p.add_argument("--lastpass", "-l", help="Path to LastPass CSV export.")
    merge_p.add_argument("--google", "-g", help="Path to Google Password Manager CSV export.")
    merge_p.add_argument("--output", "-o", required=True, help="Output path for merged Google CSV.")
    merge_p.add_argument("--notes-output", help="Optional output CSV path for separated Secure Notes.")
    merge_p.add_argument(
        "--conflict-policy",
        choices=["keep_google", "keep_lastpass", "keep_both"],
        default="keep_google",
        help="How to resolve entries with the same site+username but different passwords.",
    )
    merge_p.add_argument(
        "--include-folder",
        action="store_true",
        help="Include LastPass folder name inside Google's note field.",
    )
    merge_p.add_argument("--review", action="store_true", help="Print password review summary.")
    merge_p.set_defaults(func=_cmd_merge)

    review_p = sub.add_parser("review", help="Run password health review on a CSV file.")
    review_p.add_argument("--input", "-i", required=True, help="Path to CSV file.")
    review_p.add_argument("--format", choices=["google", "lastpass"], default="google")
    review_p.set_defaults(func=_cmd_review)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
