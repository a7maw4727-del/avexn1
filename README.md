# Pocket IPA Studio

Pocket IPA Studio is an iOS IPA metadata-inspection client with a FastAPI backend.

## What works in this version

- iOS app: choose a local `.ipa` file through the iOS Files picker.
- iOS app: validate the HTTPS API address, enforce the 250 MB client-side size limit, and send the IPA as a multipart upload.
- API: authenticate with a bearer token and inspect basic app metadata without extracting or executing the uploaded app. The iOS client uses a streamed raw-body endpoint; the web console uses the multipart endpoint.
- API: report bundle ID, app name, version, build number, minimum iOS version, supported platforms, embedded frameworks, and detected Mach-O architectures.
- Web console: choose an IPA and call the same inspection API from a browser.

## What is not implemented

- The API is not deployed by this repository. You must host it and set `API_TOKEN` before the iOS Upload button can complete a real network upload.
- The iOS app does not modify, patch, sign, or rebuild IPA files.
- Metadata inspection is not malware analysis, signature verification, entitlement verification, or a source-code recovery tool.
- The unsigned IPA from GitHub Actions is a build artifact, not an installable signed iPhone app.

## Run the API

From `backend/`:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export API_TOKEN='replace-with-a-long-random-secret'
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Check `/health`. The iOS app needs the HTTPS base address of the deployed API and the same bearer token. Do not expose the API over public plain HTTP.

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [docs/SECURITY.md](docs/SECURITY.md).

## Build iOS

Run the **Build iOS (unsigned)** workflow manually from GitHub Actions. It uses a GitHub-hosted macOS runner, XcodeGen, and Xcode to produce `PocketIPAStudio-unsigned.ipa` as an artifact. A valid Apple distribution/development certificate and matching provisioning profile are required for normal iPhone installation; do not commit these credentials.
