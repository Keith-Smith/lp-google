from __future__ import annotations

import csv
import io
from typing import Iterable

from .models import PasswordEntry, SecureNoteEntry
from .normalizer import derive_name, normalize_url


GOOGLE_CSV_HEADERS = ["name", "url", "username", "password", "note"]
LASTPASS_SECURE_NOTE_URLS = {"http://sn", "https://sn", "sn"}


def decode_csv_bytes(data: bytes) -> str:
    """Decode uploaded CSV bytes, stripping UTF-8 BOM if present."""
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _read_dict_rows(content: str) -> tuple[list[str], list[dict[str, str]]]:
    cleaned = content.lstrip("\ufeff")
    if not cleaned.strip():
        return [], []
    reader = csv.DictReader(io.StringIO(cleaned))
    if not reader.fieldnames:
        return [], []
    fieldnames = [f.strip().lower() for f in reader.fieldnames if f is not None]
    rows: list[dict[str, str]] = []
    for raw_row in reader:
        normalized_row = {
            (k.strip().lower() if k else ""): (v or "")
            for k, v in raw_row.items()
        }
        rows.append(normalized_row)
    return fieldnames, rows


def detect_csv_format(content: str) -> str:
    """Detect whether a CSV is 'lastpass', 'google', or 'unknown'."""
    fieldnames, _ = _read_dict_rows(content)
    header_set = set(fieldnames)
    if {"url", "username", "password"}.issubset(header_set):
        if "extra" in header_set or "grouping" in header_set or "totp" in header_set:
            return "lastpass"
        if "name" in header_set and "note" in header_set:
            return "google"
        return "google" if "name" in header_set else "lastpass"
    return "unknown"


def parse_lastpass_csv(
    content: str,
    include_folder_in_note: bool = False,
) -> tuple[list[PasswordEntry], list[SecureNoteEntry]]:
    """Parse a LastPass CSV export into password entries and separated Secure Notes."""
    fieldnames, rows = _read_dict_rows(content)
    if not fieldnames:
        return [], []

    entries: list[PasswordEntry] = []
    secure_notes: list[SecureNoteEntry] = []

    for idx, row in enumerate(rows, start=1):
        url = row.get("url", "").strip()
        username = row.get("username", "").strip()
        password = row.get("password", "")
        extra = row.get("extra", "").strip()
        name = row.get("name", "").strip()
        grouping = row.get("grouping", "").strip()
        totp = row.get("totp", "").strip()

        is_secure_note = url.lower() in LASTPASS_SECURE_NOTE_URLS or (
            not url and not username and not password and bool(extra)
        )
        if is_secure_note:
            secure_notes.append(
                SecureNoteEntry(
                    name=name or "Untitled Secure Note",
                    folder=grouping,
                    extra=extra,
                    url=url or "http://sn",
                )
            )
            continue

        # Skip completely blank rows
        if not url and not username and not password and not name:
            continue

        norm_url, domain = normalize_url(url)
        clean_name = derive_name(name, domain, url)

        note_parts: list[str] = []
        if include_folder_in_note and grouping:
            note_parts.append(f"Folder: {grouping}")
        if extra:
            note_parts.append(extra)
        if totp:
            note_parts.append(f"TOTP: {totp}")
        note = "\n".join(note_parts)

        entries.append(
            PasswordEntry(
                id=f"lp-{idx}",
                name=clean_name,
                url=url,
                username=username,
                password=password,
                note=note,
                source="lastpass",
                folder=grouping,
                normalized_url=norm_url,
                domain=domain,
            )
        )

    return entries, secure_notes


def parse_google_csv(content: str) -> list[PasswordEntry]:
    """Parse a Google Password Manager CSV export."""
    fieldnames, rows = _read_dict_rows(content)
    if not fieldnames:
        return []

    entries: list[PasswordEntry] = []
    for idx, row in enumerate(rows, start=1):
        name = row.get("name", "").strip()
        url = row.get("url", "").strip()
        username = row.get("username", "").strip()
        password = row.get("password", "")
        note = row.get("note", "").strip()

        if not url and not username and not password and not name:
            continue

        norm_url, domain = normalize_url(url)
        clean_name = derive_name(name, domain, url)

        entries.append(
            PasswordEntry(
                id=f"gg-{idx}",
                name=clean_name,
                url=url,
                username=username,
                password=password,
                note=note,
                source="google",
                folder="",
                normalized_url=norm_url,
                domain=domain,
            )
        )

    return entries


def export_google_csv(entries: Iterable[PasswordEntry]) -> str:
    """Serialize entries into Google Password Manager import CSV format."""
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(GOOGLE_CSV_HEADERS)
    for entry in entries:
        writer.writerow(
            [
                entry.name,
                entry.url,
                entry.username,
                entry.password,
                entry.note,
            ]
        )
    return output.getvalue()


def export_secure_notes_csv(notes: Iterable[SecureNoteEntry]) -> str:
    """Serialize separated LastPass Secure Notes to CSV so users can back them up."""
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["name", "folder", "url", "extra"])
    for note in notes:
        writer.writerow([note.name, note.folder, note.url, note.extra])
    return output.getvalue()
