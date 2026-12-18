# TriageLens notebooks

Open the links below on GitHub to read the saved work. To execute a notebook, start with Colab or local Jupyter. [Colab](#open-in-colab) | [Local Jupyter](#run-locally) | [Course index](../README.md#course-notebooks-and-results)

| Part | Notebook | What Run all does |
| --- | --- | --- |
| 2 | [Data understanding](02_data_understanding.ipynb) | Displays the saved historical audit and reference scores from the source ZIP. |
| 3 | [Data preparation](03_preparation.ipynb) | Downloads GUIDE if needed, verifies split fingerprints and creates the full tables and development exports. |
| 3.1 | [Development diagnostics](03_development_diagnostics.ipynb) | Checks the scoped exports, demonstrates preprocessing and shows the saved detector, reliability and closure probes. |
| 4 | [Supervised learning](04_supervised.ipynb) | Recreates the tables and plots from committed aggregates and shows the saved per-organisation histogram. |
| 5 | [Unsupervised learning](05_unsupervised.ipynb) | Fits clustering and novelty on the development exports and reproduces the five-fold queue comparison. |
| 6 | [Queue ranking](06_recommender.ipynb) | Compares eight orders on development queues. The [Part 6 guide](../reports/06_recommender/README.md#run-in-colab) lists the two ZIPs for Colab. |

## Open in Colab

1. Sign in to GitHub with an account that can read the private repository. On `main`, choose **Code > Download ZIP**. Keep the name `triagelens-main.zip`. [Private TriageLens repository](https://github.com/jessem8/triagelens)
2. Extract the notebook you want from that ZIP on your device. In Colab, choose **File > Upload notebook** and select its `.ipynb` file. Choose a CPU runtime.
3. In Colab's **Files** panel, upload the original ZIP to `/content`. Choose **Runtime > Run all**. If package setup asks for a restart, choose **Runtime > Restart session** and run all cells again.

Use a fresh runtime when switching source ZIPs. The earlier standalone Part 5 ZIP pairs with the archived notebook.

The revised notebooks ran on Colab for the Part 2 saved audit, Part 3.1 development diagnostics, Part 4 aggregate report and Part 5 saved results. The full Part 3 data build was previously verified locally.

## Run locally

Use Python 3.13. From the repository root, create and activate a virtual environment before installing the pinned packages.

```sh
python -m venv .venv
# PowerShell: .\.venv\Scripts\Activate.ps1
# bash or zsh: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install jupyterlab
python -m ipykernel install --user --name triagelens --display-name "Python (TriageLens)"
jupyter lab notebooks
```

JupyterLab opens the notebook folder. Open a notebook and select the `Python (TriageLens)` kernel.

## Reproduce a run

Parts 2 and 4 use committed evidence by default. The Part 2 appendix documents authorised historical replay. For supervised model training, use the commands in the Part 4 development report. Set `TRIAGELENS_PART4_FROM_RUN=1` before notebook setup to export from an existing local run. [Part 4 development report](../reports/04_supervised/README.md#reproduce-results)

To rebuild Part 3 locally, run the downloader and preparation script from the repository root.

```sh
python scripts/download_guide.py
python scripts/prepare_guide.py
```

The full build reads all three GUIDE CSVs, including records and ranks for reserved organisations. Allow about 3.5 GB for the CSVs plus working space. To reuse local CSVs, pass `--raw-dir PATH` to the preparation script. In the notebook, set `GUIDE_RAW_DIR` before setup if the files are elsewhere, such as on a mounted Drive. [Data contract](../docs/data_contract.md)

Parts 3.1 and 5 use scoped exports and run Part 3 preparation first if the files are missing. To view the committed Part 5 results from the ZIP alone, add and run this cell before setup. [Part 5 reproduction commands](../reports/05_unsupervised/README.md#reproduce)

```python
import os
os.environ["TRIAGELENS_RUN_PART5"] = "0"
```

The Part 4 holdout replay uses a Git clone and existing private predictions. Regenerate the Part 4b holdout section from committed aggregates with `python -m scripts.part4b_holdout readme`. [Part 4 replay instructions](../reports/04_supervised/final_holdout.md#limits-and-replay) | [Part 4b report](../reports/04b_supervised/README.md)

## Reproduce the follow-up analyses

Run these from the repository root after Part 3. Each uses development organisations only.

| Question | Command | Saved evidence |
| --- | --- | --- |
| Does the linear model improve on the detector's own rate? | `python -m scripts.detector_rate_baseline` | [Five folds and the exception in fold 3](../reports/04b_supervised/rate_baseline.md) |
| Are the same incidents grouped together after resampling? | `python -m scripts.cluster_stability` | [Cluster stability](../reports/05_unsupervised/stability.md) |
| How much does evidence breadth contribute to the queue order? | `python -m scripts.ranking_sensitivity` | [Breadth compared with rarity and the blend](../reports/06_recommender/README.md#evidence-breadth-on-its-own) |

The [forest analysis and export](../reports/04b_supervised/diagnostics.md) need Python **3.13.14** and a Git clone with history to check the original training recipe. You can read the saved findings without the private files. For a local model, run `python -m scripts.part4b_bundle export` once and `python -m scripts.part4b_bundle verify` to check the saved predictions. Only load bundles you created or obtained from a trusted source.

## Use existing development exports

To run Parts 3.1 and 5 with development records alone, point `TRIAGELENS_DATA_ROOT` at the directory containing these audited Part 3 exports.

```text
data/development/incidents.parquet
data/development/expert_ranks.parquet
splits/org.parquet                   # Part 5 only
```

For a development-only directory, filter `splits/org.parquet` to `org_partition = 'development'`. Part 5 checks organisations and folds against the supplied manifest and the committed audit.

Set the path before notebook setup. For example, on a mounted Colab Drive:

```python
import os
os.environ["TRIAGELENS_DATA_ROOT"] = "/content/drive/MyDrive/triagelens-development"
```


## Code and sources

The [project brief](../triagelens.md) links to the dataset and papers. The [Part 1 guide](../docs/README.md) credits the fonts and icons. We used OpenAI Codex to help write and review Python code, check notebook outputs and edit the documentation. The scripts and saved results show how to reproduce the comparisons.
