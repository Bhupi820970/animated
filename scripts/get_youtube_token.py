"""One-time helper to generate YT_REFRESH_TOKEN on your local computer.

Usage:
  1. Download your OAuth Desktop client JSON from Google Cloud Console.
  2. Save it temporarily (never commit it!) as client_secret.json.
  3. Run: python scripts/get_youtube_token.py client_secret.json
  4. Copy the printed values into GitHub Repo -> Settings -> Secrets and variables -> Actions.
  5. Delete client_secret.json afterward.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python scripts/get_youtube_token.py /path/to/client_secret.json")
        sys.exit(1)

    secret_file = Path(sys.argv[1])
    flow = InstalledAppFlow.from_client_secrets_file(str(secret_file), SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")

    raw = json.loads(secret_file.read_text(encoding="utf-8"))
    info = raw.get("installed") or raw.get("web") or {}

    print("\n=== Add these as GitHub Repository Secrets ===")
    print(f"YT_CLIENT_ID     = {info.get('client_id', '')}")
    print(f"YT_CLIENT_SECRET = {info.get('client_secret', '')}")
    print(f"YT_REFRESH_TOKEN = {creds.refresh_token}")
    print("==============================================\n")


if __name__ == "__main__":
    main()
