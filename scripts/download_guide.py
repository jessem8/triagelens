"""Download the Microsoft GUIDE dataset and check its row counts.

GUIDE is published on Kaggle as microsoft/microsoft-security-incident-prediction
(version 2, licence CDLA-Permissive-2.0). The dataset holds three CSV files:

    GUIDE_Train.csv                 training evidence rows
    GUIDE_Test.csv                  test evidence rows
    GUIDE_Test_Queue_Rankings.csv   expert queue ranks for test incidents

Kaggle's public download endpoint serves the whole dataset as one zip file
(about 538 MB) and does not need a Kaggle account or API key for this dataset.
Unzipped, the three files take about 3.5 GB.

Usage (from the repository root):

    python scripts/download_guide.py

Files go to data/raw/. Files that are already there with the expected size are
skipped, so the script is safe to run again. It only uses the Python standard
library.
"""

import csv
import sys
import urllib.request
import zipfile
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


def download_zip():
    """Download the dataset zip to data/raw/, printing progress."""
    print(f"Downloading {DATASET_URL}")
    request = urllib.request.Request(DATASET_URL, headers={"User-Agent": "triagelens"})
    with urllib.request.urlopen(request) as response, open(ZIP_PATH, "wb") as out:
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
                next_report += total // 10
    print(f"Saved {ZIP_PATH.name} ({ZIP_PATH.stat().st_size:,} bytes)")


def extract_missing(names):
    """Unzip only the files that are missing, then delete the zip."""
    with zipfile.ZipFile(ZIP_PATH) as archive:
        for name in names:
            print(f"Extracting {name}")
            archive.extract(name, RAW_DIR)
    ZIP_PATH.unlink()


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
        if not ZIP_PATH.exists():
            download_zip()
        extract_missing(missing)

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
