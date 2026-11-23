"""Portable source hashes and package-version checks shared by the run scripts."""

import hashlib
import warnings
from importlib import metadata
from pathlib import Path

# Runtime fields recorded in provenance that name an installed package.
ENVIRONMENT_PACKAGES = {
    "duckdb": "duckdb",
    "numpy": "numpy",
    "pandas": "pandas",
    "scipy": "scipy",
    "scikit_learn": "scikit-learn",
    "joblib": "joblib",
}


def source_sha256(path):
    """Hash a text source after turning CRLF into LF, so Windows and Linux checkouts agree.

    Use it for tracked text files (scripts, requirements, JSON references). Data files,
    predictions and model bundles keep the exact-byte file_sha256.
    """
    data = Path(path).read_bytes()
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def pinned_versions(requirements):
    """Read name==version pins from a requirements file."""
    pins = {}
    for line in Path(requirements).read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if "==" in line:
            name, version = line.split("==", 1)
            pins[name.strip()] = version.strip()
    return pins


def installed_version(name):
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def version_drift(expected, installed=installed_version):
    """Return {package: (expected, installed)} for every package whose version differs."""
    drift = {}
    for name, version in expected.items():
        current = installed(name)
        if current != version:
            drift[name] = (version, current)
    return drift


def warn_version_drift(expected, source):
    """Warn, without stopping, when installed packages differ from recorded versions."""
    drift = version_drift(expected)
    if drift:
        listed = ", ".join(f"{name} {want} (installed {have})" for name, (want, have) in sorted(drift.items()))
        warnings.warn(
            f"Installed packages differ from {source}: {listed}. Results may not match the recorded runs.",
            RuntimeWarning, stacklevel=2,
        )
    return drift


def recorded_versions(environment):
    """Map a recorded provenance environment to {package: version}."""
    return {package: environment[field] for field, package in ENVIRONMENT_PACKAGES.items() if field in environment}
