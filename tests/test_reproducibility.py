"""Run from the repository root: python -m unittest discover -s tests -t ."""

import tempfile
import unittest
import warnings
from pathlib import Path

from scripts.reproducibility import pinned_versions, recorded_versions, source_sha256, version_drift, warn_version_drift


class SourceHashTest(unittest.TestCase):
    def test_crlf_and_lf_sources_hash_the_same(self):
        with tempfile.TemporaryDirectory() as directory:
            lf, crlf = Path(directory, "lf.py"), Path(directory, "crlf.py")
            lf.write_bytes(b"a = 1\nb = 2\n")
            crlf.write_bytes(b"a = 1\r\nb = 2\r\n")
            self.assertEqual(source_sha256(lf), source_sha256(crlf))

    def test_content_change_changes_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            first, second = Path(directory, "a.py"), Path(directory, "b.py")
            first.write_bytes(b"a = 1\n")
            second.write_bytes(b"a = 2\n")
            self.assertNotEqual(source_sha256(first), source_sha256(second))


class VersionDriftTest(unittest.TestCase):
    def test_reads_pins_and_ignores_comments(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "requirements.txt")
            path.write_text("# comment\nnumpy==2.5.4\nscipy==1.18.1  # pinned\n\n", encoding="utf-8")
            self.assertEqual(pinned_versions(path), {"numpy": "2.5.4", "scipy": "1.18.1"})

    def test_reports_only_differences(self):
        installed = {"numpy": "2.5.4", "scipy": "1.17.0"}.get
        drift = version_drift({"numpy": "2.5.4", "scipy": "1.18.1", "absent": "1.0"}, installed)
        self.assertEqual(drift, {"scipy": ("1.18.1", "1.17.0"), "absent": ("1.0", None)})

    def test_warns_on_drift(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            warn_version_drift({"package-that-is-not-installed": "1.0"}, "a test")
        self.assertTrue(any(issubclass(w.category, RuntimeWarning) for w in caught))

    def test_maps_recorded_environment(self):
        environment = {"python": "3.13.14", "scikit_learn": "1.9.1", "threads": 2}
        self.assertEqual(recorded_versions(environment), {"scikit-learn": "1.9.1"})


if __name__ == "__main__":
    unittest.main()
