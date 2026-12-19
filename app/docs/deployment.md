# Deploy the analyst app

Use Streamlit Community Cloud with [the GitHub repository](https://github.com/jessem8/triagelens), the `part7-application` branch, `app/streamlit_app.py` and Python 3.13. The app requirements live beside the entry point. Set `HF_TOKEN` in the host secrets with read access only to the [private demonstration dataset](provenance.md). Model downloads use the public repository without a token. Never include credentials in source files or downloads.

Check the deployed branch and revision, then open the app without signing in. Verify that organisation 0 loads, the two [guide examples](user-guide.md) work and the historical comparison can be revealed. Only development examples are interactive. Keep reserved outcomes in aggregate form.

If verification fails, restore the last working release with its matching file revisions. Never disable checksum validation to recover a deployment.
