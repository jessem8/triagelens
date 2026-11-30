"""Shared input and display setup for the coursework notebooks."""

import json
import os
import shutil
import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from IPython import get_ipython
from IPython.display import display


def install_colab_packages(root):
    if root != Path("/content/triagelens-main"):
        return
    pins = dict(
        line.split("==", 1) for line in (root / "requirements.txt").read_text().splitlines()
        if line and not line.startswith("#")
    )
    # Colab manages its own Jupyter kernel. Pin the analysis packages only.
    pins.pop("ipykernel")
    pins.pop("nbclient")
    pending = []
    for package, wanted in pins.items():
        try:
            installed = version(package)
        except PackageNotFoundError:
            installed = None
        if installed != wanted:
            pending.append(f"{package}=={wanted}")
    if pending:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", *pending], check=True)
    active_mismatch = []
    for package, wanted in pins.items():
        module = "sklearn" if package == "scikit-learn" else package
        if module in sys.modules and getattr(sys.modules[module], "__version__", wanted) != wanted:
            active_mismatch.append(module)
    if active_mismatch:
        raise RuntimeError(
            "Colab had already loaded " + ", ".join(active_mismatch)
            + ". Use Runtime > Restart session, then run the notebook again."
        )


def isolated_colab_python(root):
    """Return the pinned Python used by the Part 5 runner in Colab."""
    if sys.platform != "linux" or not Path("/content").is_dir():
        return sys.executable
    uv = shutil.which("uv")
    if uv is None:
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "uv==0.11.26"], check=True)
        uv = shutil.which("uv")
    if uv is None:
        raise RuntimeError("uv is required to create the pinned Colab environment.")
    environment = root / ".venv"
    python = environment / "bin/python"
    if not python.is_file():
        subprocess.run([uv, "venv", "--python", "3.13.14", str(environment)], cwd=root, check=True)
    subprocess.run([uv, "pip", "install", "--quiet", "--python", str(python),
                    "-r", str(root / "requirements.txt")], cwd=root, check=True)
    return str(python)


def guide_raw(root, python=sys.executable):
    raw = Path(os.environ.get("GUIDE_RAW_DIR") or root / "data/raw").resolve()
    files = ("GUIDE_Train.csv", "GUIDE_Test.csv", "GUIDE_Test_Queue_Rankings.csv")
    if not os.environ.get("GUIDE_RAW_DIR") and not all((raw / name).is_file() for name in files):
        subprocess.run([python, "scripts/download_guide.py"], cwd=root, check=True)
    missing = [name for name in files if not (raw / name).is_file()]
    if missing:
        raise FileNotFoundError(f"Missing GUIDE CSVs in {raw}: {', '.join(missing)}")
    return raw


def development_root(root, *, python=sys.executable, require_manifest=False):
    data_root = Path(os.environ.get("TRIAGELENS_DATA_ROOT") or root).resolve()
    expected = ["data/development/incidents.parquet", "data/development/expert_ranks.parquet"]
    if require_manifest:
        expected.append("splits/org.parquet")
    missing = [name for name in expected if not (data_root / name).is_file()]
    if not missing:
        return data_root
    if os.environ.get("TRIAGELENS_DATA_ROOT"):
        raise FileNotFoundError(f"Missing development files in {data_root}: {', '.join(missing)}")
    print("Preparing the full GUIDE release to create the development exports.", flush=True)
    raw = guide_raw(root, python)
    subprocess.run([python, "scripts/prepare_guide.py", "--raw-dir", str(raw)], cwd=root, check=True)
    return data_root


def saved_or_replay(notebook, *, replay):
    """Register a cell magic that shows the committed output unless replay is enabled."""
    shell = get_ipython()
    if not replay:
        document = json.loads(notebook.read_text(encoding="utf-8"))
        outputs = {cell["id"]: cell.get("outputs", []) for cell in document["cells"]}

    def run_or_display(cell_id, code):
        if replay:
            shell.run_cell(code).raise_error()
            return
        for output in outputs[cell_id.strip()]:
            if output["output_type"] == "stream":
                destination = sys.stderr if output["name"] == "stderr" else sys.stdout
                print("".join(output["text"]), end="", file=destination)
            else:
                bundle = {
                    mime: "".join(value) if isinstance(value, list) else value
                    for mime, value in output["data"].items()
                }
                display(bundle, raw=True, metadata=output.get("metadata", {}))

    shell.register_magic_function(run_or_display, "cell", "saved_or_replay")
