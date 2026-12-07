# LP-Google Password Organizer & Merger

A **100% local, in-memory** Python web app and CLI tool to organize, deduplicate, merge, and review your **LastPass** and **Google Password Manager** CSV exports.

> **Security & Privacy:** Nothing is uploaded to the cloud or written to disk automatically. The web server binds to `127.0.0.1` and holds uploaded CSVs only in memory until you export or clear the session.

## Quick Start

### 1. Run the Local Web App
```powershell
python run.py
```
This starts the server at `http://127.0.0.1:8000` and opens your browser.

### 2. Export Your Passwords
- **LastPass:** LastPass Vault &rarr; **Advanced Options** &rarr; **Export** &rarr; save CSV.
- **Google Password Manager:** Go to `passwords.google.com` (or Chrome Settings &rarr; Password Manager) &rarr; **Settings** &rarr; **Export passwords**.
  *(Note: Google does not provide an API to download/upload passwords automatically; CSV export/import is the official workflow.)*

### 3. Merge, Review, & Re-import
1. Upload your LastPass CSV and/or Google CSV in the web UI.
2. Review any **Conflicts** (same site + username with different passwords) and choose **Keep Google**, **Keep LastPass**, or **Keep Both**.
3. Inspect **Secure Notes** (automatically separated from LastPass `http://sn` items) and **Password Review** (weak, short, reused, or missing passwords).
4. Click **Download Merged Google CSV** (`google_passwords_merged.csv`) and import it at `passwords.google.com` &rarr; **Settings** &rarr; **Import passwords**.

## CLI Usage

Merge from the command line:
```powershell
python run.py merge --lastpass lastpass.csv --google google.csv --output merged.csv --notes-output notes.csv --review
```

Review an existing Google CSV:
```powershell
python run.py review --input merged.csv
```

## Running Tests
```powershell
python -m unittest discover -s tests -v
```
