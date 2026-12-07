from __future__ import annotations

import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any

from flask import Flask, Response, jsonify, request, send_from_directory

from .merger import apply_conflict_resolutions, merge_passwords
from .models import MergeResult
from .normalizer import mask_password
from .parsers import (
    decode_csv_bytes,
    export_google_csv,
    export_secure_notes_csv,
    parse_google_csv,
    parse_lastpass_csv,
)
from .reviewer import review_passwords


STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_SESSIONS = 10

app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="/static")

# In-memory ephemeral store (100% local, never written to disk)
_SESSIONS: dict[str, MergeResult] = {}


def _store_session(result: MergeResult) -> str:
    if len(_SESSIONS) >= MAX_SESSIONS:
        oldest_key = next(iter(_SESSIONS))
        _SESSIONS.pop(oldest_key, None)
    session_id = uuid.uuid4().hex
    _SESSIONS[session_id] = result
    return session_id


@app.get("/")
def index() -> Response:
    return send_from_directory(STATIC_DIR, "index.html")


@app.post("/api/analyze")
def analyze_csvs() -> tuple[Response, int] | Response:
    lp_file = request.files.get("lastpass_file")
    gg_file = request.files.get("google_file")
    include_folder_in_note = (
        request.form.get("include_folder_in_note", "false").lower() == "true"
    )

    if (lp_file is None or not lp_file.filename) and (
        gg_file is None or not gg_file.filename
    ):
        return (
            jsonify(
                {"detail": "Please upload at least one CSV file (LastPass and/or Google)."}
            ),
            400,
        )

    lp_entries = []
    secure_notes = []
    if lp_file is not None and lp_file.filename:
        lp_text = decode_csv_bytes(lp_file.read())
        lp_entries, secure_notes = parse_lastpass_csv(
            lp_text, include_folder_in_note=include_folder_in_note
        )

    gg_entries = []
    if gg_file is not None and gg_file.filename:
        gg_text = decode_csv_bytes(gg_file.read())
        gg_entries = parse_google_csv(gg_text)

    if not lp_entries and not gg_entries and not secure_notes:
        return (
            jsonify(
                {
                    "detail": "No password entries or secure notes were found in the uploaded CSV(s)."
                }
            ),
            400,
        )

    result = merge_passwords(
        google_entries=gg_entries,
        lastpass_entries=lp_entries,
        secure_notes=secure_notes,
    )
    session_id = _store_session(result)

    review_input = list(result.entries) + [c.google_entry for c in result.conflicts]
    review = review_passwords(review_input)

    payload: dict[str, Any] = {
        "session_id": session_id,
        "stats": asdict(result.stats),
        "entries": [
            {
                "id": e.id,
                "name": e.name,
                "url": e.url,
                "domain": e.domain,
                "username": e.username,
                "password_mask": mask_password(e.password),
                "note": e.note,
                "folder": e.folder,
                "source": e.source,
            }
            for e in result.entries
        ],
        "conflicts": [
            {
                "id": c.id,
                "domain": c.domain,
                "normalized_url": c.normalized_url,
                "username": c.username,
                "resolution": c.resolution,
                "google_entry": {
                    "id": c.google_entry.id,
                    "name": c.google_entry.name,
                    "url": c.google_entry.url,
                    "username": c.google_entry.username,
                    "password": c.google_entry.password,
                    "password_mask": mask_password(c.google_entry.password),
                    "note": c.google_entry.note,
                },
                "lastpass_entry": {
                    "id": c.lastpass_entry.id,
                    "name": c.lastpass_entry.name,
                    "url": c.lastpass_entry.url,
                    "username": c.lastpass_entry.username,
                    "password": c.lastpass_entry.password,
                    "password_mask": mask_password(c.lastpass_entry.password),
                    "note": c.lastpass_entry.note,
                    "folder": c.lastpass_entry.folder,
                },
            }
            for c in result.conflicts
        ],
        "secure_notes": [asdict(n) for n in result.secure_notes],
        "review": {
            "total_checked": review.total_checked,
            "weak_count": review.weak_count,
            "reused_groups_count": review.reused_groups_count,
            "reused_entries_count": review.reused_entries_count,
            "missing_count": review.missing_count,
            "insecure_url_count": review.insecure_url_count,
            "issues": [asdict(i) for i in review.issues],
            "reused_groups": [asdict(g) for g in review.reused_groups],
        },
    }
    return jsonify(payload)


@app.post("/api/export")
def export_merged() -> tuple[Response, int] | Response:
    req = request.get_json(silent=True) or {}
    session_id = req.get("session_id", "")
    result = _SESSIONS.get(session_id)
    if result is None:
        return (
            jsonify(
                {"detail": "Session expired or not found. Please re-upload your CSV files."}
            ),
            404,
        )

    excluded = set(req.get("excluded_ids") or [])
    resolutions = req.get("resolutions") or {}
    default_resolution = req.get("default_resolution", "keep_google")

    filtered_base = [e for e in result.entries if e.id not in excluded]
    for conflict in result.conflicts:
        if conflict.id in resolutions:
            conflict.resolution = resolutions[conflict.id]

    final_entries = apply_conflict_resolutions(
        filtered_base,
        result.conflicts,
        default_resolution=default_resolution,
    )
    csv_text = export_google_csv(final_entries)
    return Response(
        csv_text.encode("utf-8"),
        mimetype="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="google_passwords_merged.csv"'
        },
    )


@app.post("/api/export-notes")
def export_notes() -> tuple[Response, int] | Response:
    req = request.get_json(silent=True) or {}
    session_id = req.get("session_id", "")
    result = _SESSIONS.get(session_id)
    if result is None:
        return (
            jsonify(
                {"detail": "Session expired or not found. Please re-upload your CSV files."}
            ),
            404,
        )

    csv_text = export_secure_notes_csv(result.secure_notes)
    return Response(
        csv_text.encode("utf-8"),
        mimetype="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="lastpass_secure_notes.csv"'
        },
    )


@app.delete("/api/session/<session_id>")
def clear_session(session_id: str) -> Response:
    _SESSIONS.pop(session_id, None)
    return Response("cleared", mimetype="text/plain")
