# Reproduce the demo

From the repository root, use a clean Python 3.13 environment (reference version 3.13.14) and authenticate to the two [private Hugging Face repositories](provenance.md). Keep credentials outside Git.

```sh
python -m pip install -r app/requirements.txt
hf auth login
python app/check_queue.py
python -m streamlit run app/streamlit_app.py
```

The app downloads pinned files through the Hub cache. For offline use, warm the cache including expert replay or set TRIAGELENS_ARTIFACT_DIR and TRIAGELENS_DATA_DIR to verified directories with the expected filenames. Put the original grading files at the root of the local artifact directory. Use the project training environment and `python -m scripts.part4b_bundle verify` for the original forest probe. Never rerun reserved scoring to reproduce the app.
