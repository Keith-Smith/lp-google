from __future__ import annotations

from dataclasses import replace

from .models import (
    ConflictEntry,
    ConflictResolution,
    MergeResult,
    MergeStats,
    PasswordEntry,
    SecureNoteEntry,
)


def _match_key(entry: PasswordEntry) -> tuple[str, str]:
    site_key = entry.normalized_url or f"name:{entry.name.strip().lower()}"
    user_key = entry.username.strip().lower()
    return (site_key, user_key)


def _merge_notes(primary: str, secondary: str) -> str:
    p = (primary or "").strip()
    s = (secondary or "").strip()
    if not p:
        return s
    if not s or s in p:
        return p
    if p in s:
        return s
    return f"{p}\n---\n{s}"


def _dedupe_within_source(
    entries: list[PasswordEntry],
) -> tuple[list[PasswordEntry], int]:
    """Collapse exact (site, username, password) duplicates within one source."""
    deduped: list[PasswordEntry] = []
    seen: dict[tuple[str, str, str], int] = {}
    removed = 0

    for entry in entries:
        site_key, user_key = _match_key(entry)
        full_key = (site_key, user_key, entry.password)
        if full_key in seen:
            idx = seen[full_key]
            existing = deduped[idx]
            existing.note = _merge_notes(existing.note, entry.note)
            if not existing.folder and entry.folder:
                existing.folder = entry.folder
            removed += 1
        else:
            seen[full_key] = len(deduped)
            deduped.append(replace(entry))

    return deduped, removed


def sort_entries(entries: list[PasswordEntry]) -> list[PasswordEntry]:
    """Organize entries alphabetically by domain/name, then name, then username."""
    return sorted(
        entries,
        key=lambda e: (
            (e.domain or e.name).lower(),
            e.name.lower(),
            e.username.lower(),
        ),
    )


def merge_passwords(
    google_entries: list[PasswordEntry],
    lastpass_entries: list[PasswordEntry],
    secure_notes: list[SecureNoteEntry] | None = None,
) -> MergeResult:
    """Organize, deduplicate, and merge Google and LastPass password lists."""
    notes_list = list(secure_notes or [])
    deduped_google, gg_removed = _dedupe_within_source(google_entries)
    deduped_lp, lp_removed = _dedupe_within_source(lastpass_entries)

    stats = MergeStats(
        google_total=len(google_entries),
        lastpass_total=len(lastpass_entries),
        lastpass_secure_notes=len(notes_list),
        within_source_duplicates_removed=gg_removed + lp_removed,
    )

    # Map match_key -> list of indices in `merged_entries` for Google entries
    merged_entries: list[PasswordEntry] = [replace(e) for e in deduped_google]
    google_index: dict[tuple[str, str], list[int]] = {}
    for idx, entry in enumerate(merged_entries):
        google_index.setdefault(_match_key(entry), []).append(idx)

    conflicts: list[ConflictEntry] = []
    conflicted_google_indices: set[int] = set()

    for lp_entry in deduped_lp:
        key = _match_key(lp_entry)
        gg_indices = google_index.get(key)

        if not gg_indices:
            merged_entries.append(replace(lp_entry))
            continue

        # Check if any Google entry for this site+username has the exact same password
        exact_match_idx = next(
            (i for i in gg_indices if merged_entries[i].password == lp_entry.password),
            None,
        )
        if exact_match_idx is not None:
            target = merged_entries[exact_match_idx]
            target.note = _merge_notes(target.note, lp_entry.note)
            if not target.folder and lp_entry.folder:
                target.folder = lp_entry.folder
            target.source = "merged"
            stats.exact_duplicates_removed += 1
        else:
            # Password differs for the same site + username -> flag conflict
            primary_gg_idx = gg_indices[0]
            conflicted_google_indices.add(primary_gg_idx)
            conflicts.append(
                ConflictEntry(
                    id=f"conflict-{len(conflicts) + 1}",
                    domain=lp_entry.domain or merged_entries[primary_gg_idx].domain,
                    normalized_url=key[0],
                    username=lp_entry.username or merged_entries[primary_gg_idx].username,
                    google_entry=replace(merged_entries[primary_gg_idx]),
                    lastpass_entry=replace(lp_entry),
                    resolution="unresolved",
                )
            )

    # Remove conflicted Google entries from the non-conflicted merged list
    # so they are only added once resolved (avoiding accidental duplication).
    clean_entries = [
        entry
        for idx, entry in enumerate(merged_entries)
        if idx not in conflicted_google_indices
    ]

    clean_entries = sort_entries(clean_entries)
    stats.conflicts_count = len(conflicts)
    stats.merged_total = len(clean_entries)

    return MergeResult(
        entries=clean_entries,
        conflicts=conflicts,
        secure_notes=notes_list,
        stats=stats,
    )


def apply_conflict_resolutions(
    base_entries: list[PasswordEntry],
    conflicts: list[ConflictEntry],
    default_resolution: ConflictResolution = "keep_google",
) -> list[PasswordEntry]:
    """Combine base entries with resolved conflict entries and sort."""
    final_entries = [replace(e) for e in base_entries]

    for conflict in conflicts:
        choice = conflict.resolution
        if choice == "unresolved":
            choice = default_resolution

        if choice == "keep_google":
            final_entries.append(replace(conflict.google_entry))
        elif choice == "keep_lastpass":
            final_entries.append(replace(conflict.lastpass_entry))
        elif choice == "keep_both":
            final_entries.append(replace(conflict.google_entry))
            final_entries.append(replace(conflict.lastpass_entry))

    deduped, _ = _dedupe_within_source(final_entries)
    return sort_entries(deduped)
