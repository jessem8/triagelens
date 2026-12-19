# Private deployment

Use Streamlit Community Cloud with the private GitHub repository, the `part7-application` branch, `app/streamlit_app.py` and Python 3.13. The app requirements live beside the entry point. Configure HF_TOKEN in the host secrets with read access only to the two private repositories listed in [Provenance](provenance.md).

Verify the deployed revision, runtime and private access before sharing. Check a cold start, the two guide examples, expert replay, failed authentication and an anonymous visit. Only invite approved viewers. For recovery, revert the release commit with its matching artifact pins. Keep a failed first deployment private and run the local demo.
