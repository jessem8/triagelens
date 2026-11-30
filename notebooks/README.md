# TriageLens notebooks

| Part | Notebook | Run all |
| --- | --- | --- |
| 2 | [Data understanding](02_data_understanding.ipynb) | Shows the saved historical audit, including the original detector and queue references. |
| 3 | [Data preparation](03_preparation.ipynb) | Downloads GUIDE if needed, rebuilds the full preparation tables and scoped development exports, and checks the split fingerprints. |
| 3.1 | [Development diagnostics](03_development_diagnostics.ipynb) | Checks the development cohorts and demonstrates preprocessing and novelty. Shows the saved detector, reliability and closure probes. |
| 4 | [Supervised learning](04_supervised.ipynb) | Recreates the tables and plots from the committed aggregates and shows the saved per-organisation histogram. |
| 5 | [Unsupervised learning](05_unsupervised.ipynb) | Fits the development clustering and novelty models and reproduces the five-fold queue comparison. |

Part 1 is a written brief with reproducible figures. Part 4b has a separate report and Python scripts. [Part 1 brief](../docs/01_business_understanding.md) · [Part 4b report](../reports/04b_supervised/README.md)

## Open in Colab

1. Sign in to GitHub with an account that can read the private repository. On `main`, choose **Code > Download ZIP**. Keep the name `triagelens-main.zip`. [Private TriageLens repository](https://github.com/jessem8/triagelens)
2. Extract the notebook you want from that ZIP on your device. In Colab, choose **File > Upload notebook** and open the `.ipynb`. Choose the CPU runtime.
3. In Colab's **Files** panel, upload the original ZIP to `/content`. Then choose **Runtime > Run all**. The setup cell unpacks the source and finds the pinned package list. If package setup asks for a restart, choose **Runtime > Restart session** and run all cells again.

Use a fresh runtime when switching to a new project ZIP. The earlier standalone Part 5 ZIP belongs with its archived notebook. The current notebooks use the GitHub source ZIP.

Parts 2 and 4 run from the source archive alone. Part 3 needs about 3.5 GB for the extracted GUIDE CSVs plus working space. If you have those CSVs on Drive, mount it and set `GUIDE_RAW_DIR` to their directory in a cell before the project setup cell. When the Part 3.1 or Part 5 development inputs are missing, setup runs the full Part 3 preparation first.

To view Part 5's committed results, add and run a cell with the following lines before its setup cell.

```python
import os
os.environ["TRIAGELENS_RUN_PART5"] = "0"
```

For local Jupyter, install `requirements.txt` under Python 3.13 and open the notebooks from the repository checkout.

## Use existing development exports

For Part 3.1 and Part 5, set `TRIAGELENS_DATA_ROOT` to a separate directory with the following paths. The notebooks use those inputs directly and skip the GUIDE download and full preparation build.

```text
data/development/incidents.parquet
data/development/expert_ranks.parquet
splits/org.parquet                   # Part 5 only
```

Use the incident and rank exports from the audited Part 3 build. For a directory that contains only development records, supply an organisation manifest filtered to `org_partition = 'development'` at `splits/org.parquet`. The full manifest also lists the reserved organisation IDs. The Part 5 runner checks the input organisations and folds against the supplied manifest and compares the fold counts with the committed preparation audit.

For example, if the directory is already available on a mounted Drive, add and run this cell before setup, adjusting the path to your copy.

```python
import os
os.environ["TRIAGELENS_DATA_ROOT"] = "/content/drive/MyDrive/triagelens-development"
```
