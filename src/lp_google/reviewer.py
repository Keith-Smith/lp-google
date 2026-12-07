from __future__ import annotations

import re

from .models import PasswordEntry, PasswordIssue, PasswordReviewReport, ReusedPasswordGroup
from .normalizer import mask_password


_COMMON_WEAK_PASSWORDS = {
    "password",
    "123456",
    "12345678",
    "123456789",
    "qwerty",
    "abc123",
    "letmein",
    "welcome",
    "admin",
    "iloveyou",
    "monkey",
    "dragon",
    "passw0rd",
}

_LOCALHOST_RE = re.compile(r"^https?://(localhost|127\.0\.0\.1)(:|/|$)", re.IGNORECASE)


def _char_classes(pw: str) -> int:
    classes = 0
    if any(c.islower() for c in pw):
        classes += 1
    if any(c.isupper() for c in pw):
        classes += 1
    if any(c.isdigit() for c in pw):
        classes += 1
    if any(not c.isalnum() for c in pw):
        classes += 1
    return classes


def review_passwords(entries: list[PasswordEntry]) -> PasswordReviewReport:
    """Analyze password entries for weak, reused, missing, and insecure-URL issues."""
    report = PasswordReviewReport(total_checked=len(entries))
    pw_groups: dict[str, list[PasswordEntry]] = {}

    for entry in entries:
        pw = entry.password or ""
        if not pw:
            report.missing_count += 1
            report.issues.append(
                PasswordIssue(
                    entry_id=entry.id,
                    name=entry.name,
                    domain=entry.domain,
                    username=entry.username,
                    url=entry.url,
                    source=entry.source,
                    severity="high",
                    category="missing",
                    detail="Password is empty.",
                )
            )
        else:
            pw_groups.setdefault(pw, []).append(entry)
            lower_pw = pw.lower()
            classes = _char_classes(pw)

            if lower_pw in _COMMON_WEAK_PASSWORDS:
                report.weak_count += 1
                report.issues.append(
                    PasswordIssue(
                        entry_id=entry.id,
                        name=entry.name,
                        domain=entry.domain,
                        username=entry.username,
                        url=entry.url,
                        source=entry.source,
                        severity="high",
                        category="weak",
                        detail="Commonly guessed password.",
                    )
                )
            elif len(pw) < 8:
                report.weak_count += 1
                report.issues.append(
                    PasswordIssue(
                        entry_id=entry.id,
                        name=entry.name,
                        domain=entry.domain,
                        username=entry.username,
                        url=entry.url,
                        source=entry.source,
                        severity="high",
                        category="weak",
                        detail=f"Very short password ({len(pw)} chars; recommend 12+).",
                    )
                )
            elif len(pw) < 12 or classes <= 1:
                report.weak_count += 1
                reason = (
                    f"Short password ({len(pw)} chars; recommend 12+)."
                    if len(pw) < 12
                    else "Uses only one character type (e.g., all letters or all digits)."
                )
                report.issues.append(
                    PasswordIssue(
                        entry_id=entry.id,
                        name=entry.name,
                        domain=entry.domain,
                        username=entry.username,
                        url=entry.url,
                        source=entry.source,
                        severity="medium",
                        category="weak",
                        detail=reason,
                    )
                )

        if entry.url.lower().startswith("http://") and not _LOCALHOST_RE.match(entry.url):
            report.insecure_url_count += 1
            report.issues.append(
                PasswordIssue(
                    entry_id=entry.id,
                    name=entry.name,
                    domain=entry.domain,
                    username=entry.username,
                    url=entry.url,
                    source=entry.source,
                    severity="low",
                    category="insecure_url",
                    detail="Stored URL uses http:// instead of https://.",
                )
            )

    for pw, group in pw_groups.items():
        if len(group) > 1:
            report.reused_groups_count += 1
            report.reused_entries_count += len(group)
            report.reused_groups.append(
                ReusedPasswordGroup(
                    password_mask=mask_password(pw),
                    count=len(group),
                    entries=[
                        {
                            "entry_id": e.id,
                            "name": e.name,
                            "domain": e.domain,
                            "username": e.username,
                            "source": e.source,
                        }
                        for e in group
                    ],
                )
            )
            for e in group:
                report.issues.append(
                    PasswordIssue(
                        entry_id=e.id,
                        name=e.name,
                        domain=e.domain,
                        username=e.username,
                        url=e.url,
                        source=e.source,
                        severity="medium",
                        category="reused",
                        detail=f"Password is reused across {len(group)} accounts.",
                    )
                )

    report.reused_groups.sort(key=lambda g: g.count, reverse=True)
    severity_rank = {"high": 0, "medium": 1, "low": 2}
    report.issues.sort(key=lambda i: (severity_rank[i.severity], i.domain.lower(), i.name.lower()))
    return report
