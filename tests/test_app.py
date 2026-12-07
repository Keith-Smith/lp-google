from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from lp_google.app import app


class TestWebApp(unittest.TestCase):
    def setUp(self) -> None:
        self.client = app.test_client()

    def test_index_serves_html(self) -> None:
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("LP-Google Password Merger", res.get_data(as_text=True))

    def test_analyze_and_export_flow(self) -> None:
        lp_csv = (
            "url,username,password,totp,extra,name,grouping,fav\n"
            "https://example.com,alice,PassOne!123,,,Example,Personal,0\n"
            "http://sn,,, ,Secret Note Text,My Note,Notes,0\n"
        ).encode("utf-8")
        gg_csv = (
            "name,url,username,password,note\n"
            "Example,https://www.example.com/,alice,PassTwo!456,gg\n"
        ).encode("utf-8")

        analyze_res = self.client.post(
            "/api/analyze",
            data={
                "lastpass_file": (io.BytesIO(lp_csv), "lastpass.csv"),
                "google_file": (io.BytesIO(gg_csv), "google.csv"),
                "include_folder_in_note": "false",
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(analyze_res.status_code, 200)
        data = analyze_res.get_json()
        self.assertEqual(data["stats"]["conflicts_count"], 1)
        self.assertEqual(data["stats"]["lastpass_secure_notes"], 1)

        conflict_id = data["conflicts"][0]["id"]
        export_res = self.client.post(
            "/api/export",
            json={
                "session_id": data["session_id"],
                "resolutions": {conflict_id: "keep_lastpass"},
                "default_resolution": "keep_google",
                "excluded_ids": [],
            },
        )
        self.assertEqual(export_res.status_code, 200)
        export_text = export_res.get_data(as_text=True)
        self.assertIn("PassOne!123", export_text)
        self.assertNotIn("PassTwo!456", export_text)

        notes_res = self.client.post(
            "/api/export-notes",
            json={"session_id": data["session_id"]},
        )
        self.assertEqual(notes_res.status_code, 200)
        self.assertIn("Secret Note Text", notes_res.get_data(as_text=True))

        clear_res = self.client.delete(f"/api/session/{data['session_id']}")
        self.assertEqual(clear_res.status_code, 200)


if __name__ == "__main__":
    unittest.main()
