from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


SourceType = Literal["google", "lastpass", "merged"]
ConflictResolution = Literal["unresolved", "keep_google", "keep_lastpass", "keep_both"]


@dataclass
class PasswordEntry:
    """Normalized password entry compatible with Google Password Manager CSV."""

    name: str
    url: str
    username: str
    password: str
    note: str = ""
    source: SourceType = "google"
    folder: str = ""
    normalized_url: str = ""
    domain: str = ""
    id: str = ""


@dataclass
class SecureNoteEntry:
    """Non-password Secure Note item extracted from LastPass CSV."""

    name: str
    folder: str
    extra: str
    url: str = "http://sn"


@dataclass
class ConflictEntry:
    """Represents a matching site+username with different passwords."""

    id: str
    domain: str
    normalized_url: str
    username: str
    google_entry: PasswordEntry
    lastpass_entry: PasswordEntry
    resolution: ConflictResolution = "unresolved"


@dataclass
class MergeStats:
    google_total: int = 0
    lastpass_total: int = 0
    lastpass_secure_notes: int = 0
    exact_duplicates_removed: int = 0
    within_source_duplicates_removed: int = 0
    conflicts_count: int = 0
    merged_total: int = 0


@dataclass
class MergeResult:
    entries: list[PasswordEntry] = field(default_factory=list)
    conflicts: list[ConflictEntry] = field(default_factory=list)
    secure_notes: list[SecureNoteEntry] = field(default_factory=list)
    stats: MergeStats = field(default_factory=MergeStats)


@dataclass
class PasswordIssue:
    entry_id: str
    name: str
    domain: str
    username: str
    url: str
    source: str
    severity: Literal["high", "medium", "low"]
    category: Literal["weak", "reused", "missing", "insecure_url"]
    detail: str


@dataclass
class ReusedPasswordGroup:
    password_mask: str
    count: int
    entries: list[dict[str, str]] = field(default_factory=list)


@dataclass
class PasswordReviewReport:
    total_checked: int = 0
    weak_count: int = 0
    reused_groups_count: int = 0
    reused_entries_count: int = 0
    missing_count: int = 0
    insecure_url_count: int = 0
    issues: list[PasswordIssue] = field(default_factory=list)
    reused_groups: list[ReusedPasswordGroup] = field(default_factory=list)
