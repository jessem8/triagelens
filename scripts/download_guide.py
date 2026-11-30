"""Download the Microsoft GUIDE dataset and check its row counts.

GUIDE is published on Kaggle as microsoft/microsoft-security-incident-prediction
(version 2, licence CDLA-Permissive-2.0). The dataset holds three CSV files:

    GUIDE_Train.csv                 training evidence rows
    GUIDE_Test.csv                  test evidence rows
    GUIDE_Test_Queue_Rankings.csv   expert queue ranks for test incidents

Kaggle's public download endpoint serves the whole dataset as one zip file
(about 538 MB). A Kaggle account is optional. When KAGGLE_USERNAME and
KAGGLE_KEY are set, or ~/.kaggle/kaggle.json exists, those credentials are
sent. If Kaggle rejects them, the public download is used. The key is never
printed. Unzipped, the three files take about 3.5 GB.

Usage (from the repository root):

    python scripts/download_guide.py

Files go to data/raw/ under the names above, including when the zip stores
them in a subdirectory. Files that are already there with the expected size
are skipped, so the script is safe to run again. It only uses the Python
standard library.
"""

import base64
import csv
import json
import os
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
import zlib
from pathlib import Path

DATASET_URL = (
    "https://www.kaggle.com/api/v1/datasets/download/"
    "microsoft/microsoft-security-incident-prediction"
)

# File name -> (size in bytes, expected number of data rows, header excluded).
# Sizes come from Kaggle's file list; row counts come from triagelens.md.
EXPECTED = {
    "GUIDE_Train.csv": (2_425_409_087, 9_516_837),
    "GUIDE_Test.csv": (1_087_963_831, 4_147_992),
    "GUIDE_Test_Queue_Rankings.csv": (136_325, 9_980),
}

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = REPO_ROOT / "data" / "raw"
ZIP_PATH = RAW_DIR / "guide_archive.zip"


def already_downloaded(name):
    """True if the file exists and has the size Kaggle reports."""
    path = RAW_DIR / name
    expected_size = EXPECTED[name][0]
    return path.exists() and path.stat().st_size == expected_size


def kaggle_credentials():
    """Username and key from the environment or ~/.kaggle/kaggle.json."""
    username = os.environ.get("KAGGLE_USERNAME", "").strip()
    key = os.environ.get("KAGGLE_KEY", "").strip()
    if username and key:
        return username, key
    path = Path.home() / ".kaggle" / "kaggle.json"
    if not path.is_file():
        return "", ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "", ""
    username = str(data.get("username", "")).strip()
    key = str(data.get("key", "")).strip()
    if username and key:
        return username, key
    return "", ""


class _DropAuthorizationOnRedirect(urllib.request.HTTPRedirectHandler):
    """Keep Kaggle basic auth off the signed storage URL."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is None:
            return None
        for header in list(redirected.headers):
            if header.lower() == "authorization":
                del redirected.headers[header]
        redirected.unredirected_hdrs.pop("Authorization", None)
        return redirected


def open_download(use_auth):
    """Open the dataset response. Auth is not forwarded to object storage."""
    headers = {"User-Agent": "triagelens"}
    if use_auth:
        username, key = kaggle_credentials()
        basic = base64.b64encode(f"{username}:{key}".encode()).decode("ascii")
        headers["Authorization"] = f"Basic {basic}"
    request = urllib.request.Request(DATASET_URL, headers=headers)
    opener = urllib.request.build_opener(_DropAuthorizationOnRedirect)
    return opener.open(request, timeout=180)


def archive_members(archive):
    members = {}
    for member in archive.infolist():
        name = Path(member.filename).name
        if name in EXPECTED:
            if member.file_size != EXPECTED[name][0] or name in members:
                raise zipfile.BadZipFile(f"Unexpected GUIDE archive member: {name}")
            members[name] = member
    if members.keys() != EXPECTED.keys():
        raise zipfile.BadZipFile("The archive is missing a GUIDE CSV.")
    return members


def validate_zip(path):
    with zipfile.ZipFile(path) as archive:
        archive_members(archive)
        damaged = archive.testzip()
        if damaged is not None:
            raise zipfile.BadZipFile(f"Damaged archive member: {damaged}")


def download_zip(destination):
    """Stream a new archive into a private staging directory."""
    print(f"Downloading {DATASET_URL}")
    username, key = kaggle_credentials()
    attempts = (True, False) if username and key else (False,)
    last_error = None
    for use_auth in attempts:
        try:
            response = open_download(use_auth)
        except urllib.error.HTTPError as exc:
            last_error = exc
            if use_auth and exc.code in (401, 403):
                print("Kaggle rejected the API credentials. Trying the public download.")
                continue
            raise
        with response, open(destination, "wb") as out:
            total = int(response.headers.get("Content-Length", 0))
            done = 0
            next_report = 0
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if total and done >= next_report:
                    print(f"  {done / 1e6:,.0f} / {total / 1e6:,.0f} MB")
                    next_report += total // 10 or 1
        return
    if last_error is not None:
        raise last_error
    raise RuntimeError(f"Could not download {DATASET_URL}")


def extract_missing(names, staging):
    """Publish each complete CSV after reading it through its ZIP checksum."""
    with zipfile.ZipFile(ZIP_PATH) as archive:
        chosen = archive_members(archive)
        for name in names:
            print(f"Extracting {name}")
            staged = staging / name
            with archive.open(chosen[name]) as src, open(staged, "wb") as dest:
                shutil.copyfileobj(src, dest, length=1024 * 1024)
            staged.replace(RAW_DIR / name)
    ZIP_PATH.unlink(missing_ok=True)


def count_rows(path):
    """Count data rows with the csv module, so quoted line breaks count once."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        next(reader)  # skip the header
        return sum(1 for _ in reader)


def main():
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    missing = [name for name in EXPECTED if not already_downloaded(name)]
    for name in EXPECTED:
        if name not in missing:
            print(f"Skipping {name}: already downloaded")

    if missing:
        with tempfile.TemporaryDirectory(dir=RAW_DIR) as directory:
            staging = Path(directory)
            try:
                validate_zip(ZIP_PATH)
            except (FileNotFoundError, zipfile.BadZipFile, EOFError, zlib.error):
                if ZIP_PATH.exists():
                    print("Cached GUIDE archive is incomplete. Downloading a replacement.")
                staged_zip = staging / ZIP_PATH.name
                download_zip(staged_zip)
                validate_zip(staged_zip)
                staged_zip.replace(ZIP_PATH)
            extract_missing(missing, staging)

    print("\nChecking row counts")
    all_ok = True
    for name, (expected_size, expected_rows) in EXPECTED.items():
        path = RAW_DIR / name
        size = path.stat().st_size
        rows = count_rows(path)
        ok = rows == expected_rows and size == expected_size
        all_ok = all_ok and ok
        status = "PASS" if ok else "FAIL"
        print(f"  {status}  {name}: {rows:,} rows (expected {expected_rows:,}), "
              f"{size:,} bytes (expected {expected_size:,})")

    if all_ok:
        print("\nPASS: all three GUIDE files are complete.")
        return 0
    print("\nFAIL: at least one file does not match. Delete it and run again.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
