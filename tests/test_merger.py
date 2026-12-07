from __future__ import annotations

import sys
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from lp_google.merger import apply_conflict_resolutions, merge_passwords
from lp_google.normalizer import normalize_url
from lp_google.parsers import (
    export_google_csv,
    parse_google_csv,
    parse_lastpass_csv,
)
from lp_google.reviewer import review_passwords


class TestNormalizerAndParsers(unittest.TestCase):
    def test_normalize_url_variants(self) -> None:
        self.assertEqual(normalize_url("https://www.Example.com/login"), ("example.com", "example.com"))
        self.assertEqual(normalize_url("http://example.com/"), ("example.com", "example.com"))
        self.assertEqual(normalize_url("https://sub.example.com:8443/app"), ("sub.example.com:8443", "sub.example.com"))
        self.assertEqual(
            normalize_url("android://hash123@com.example.app/"),
            ("android://com.example.app", "com.example.app"),
        )

    def test_parse_lastpass_separates_secure_notes(self) -> None:
        lp_csv = (
            "url,username,password,totp,extra,name,grouping,fav\n"
            "https://github.com/login,alice,S3cure!Pass#99,,dev acct,GitHub,Work,0\n"
            'http://sn,,,"","Line 1\nLine 2",WiFi Key,Home,0\n'
        )
        entries, notes = parse_lastpass_csv(lp_csv, include_folder_in_note=True)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].name, "GitHub")
        self.assertIn("Folder: Work", entries[0].note)
        self.assertIn("dev acct", entries[0].note)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].name, "WiFi Key")
        self.assertIn("Line 2", notes[0].extra)

    def test_parse_google_and_export_roundtrip(self) -> None:
        gg_csv = (
            "name,url,username,password,note\n"
            "GitHub,https://github.com,alice,S3cure!Pass#99,primary\n"
        )
        entries = parse_google_csv(gg_csv)
        self.assertEqual(len(entries), 1)
        exported = export_google_csv(entries)
        re_parsed = parse_google_csv(exported)
        self.assertEqual(len(re_parsed), 1)
        self.assertEqual(re_parsed[0].username, "alice")
        self.assertEqual(re_parsed[0].password, "S3cure!Pass#99")


class TestMergerAndReviewer(unittest.TestCase):
    def test_merge_dedupes_and_flags_conflicts(self) -> None:
        gg_csv = (
            "name,url,username,password,note\n"
            "GitHub,https://github.com,alice,SamePass123!,gg note\n"
            "Bank,https://mybank.com,alice,GoogleBankPw1!,old\n"
            "OnlyGoogle,https://onlygoogle.com,bob,UniqueGG#2026,\n"
        )
        lp_csv = (
            "url,username,password,totp,extra,name,grouping,fav\n"
            "http://www.github.com/login,alice,SamePass123!,,lp note,GitHub,Work,0\n"
            "https://www.mybank.com/,alice,LastPassBankPw2!,,new,My Bank,Finance,0\n"
            "https://onlylp.org,carol,UniqueLP#2026,,,OnlyLP,Personal,0\n"
            "http://sn,,, ,secret note,Passport,Docs,0\n"
        )
        gg = parse_google_csv(gg_csv)
        lp, notes = parse_lastpass_csv(lp_csv)

        result = merge_passwords(gg, lp, notes)
        self.assertEqual(result.stats.exact_duplicates_removed, 1)
        self.assertEqual(result.stats.conflicts_count, 1)
        self.assertEqual(result.stats.lastpass_secure_notes, 1)
        # Base entries: GitHub (merged), OnlyGoogle, OnlyLP -> 3
        self.assertEqual(len(result.entries), 3)

        # Resolve conflict as keep_lastpass
        result.conflicts[0].resolution = "keep_lastpass"
        final_entries = apply_conflict_resolutions(result.entries, result.conflicts)
        self.assertEqual(len(final_entries), 4)
        bank = next(e for e in final_entries if e.domain == "mybank.com")
        self.assertEqual(bank.password, "LastPassBankPw2!")

        # Resolve as keep_both
        result.conflicts[0].resolution = "keep_both"
        final_both = apply_conflict_resolutions(result.entries, result.conflicts)
        self.assertEqual(len(final_both), 5)

    def test_password_review_detects_weak_reused_missing_and_http(self) -> None:
        gg_csv = (
            "name,url,username,password,note\n"
            "SiteA,http://sitea.com,user1,123456,\n"
            "SiteB,https://siteb.com,user2,SharedPass!1,\n"
            "SiteC,https://sitec.com,user3,SharedPass!1,\n"
            "SiteD,https://sited.com,user4,,\n"
        )
        entries = parse_google_csv(gg_csv)
        report = review_passwords(entries)
        self.assertEqual(report.total_checked, 4)
        self.assertEqual(report.weak_count, 1)
        self.assertEqual(report.reused_groups_count, 1)
        self.assertEqual(report.reused_entries_count, 2)
        self.assertEqual(report.missing_count, 1)
        self.assertEqual(report.insecure_url_count, 1)


if __name__ == "__main__":
    unittest.main()
