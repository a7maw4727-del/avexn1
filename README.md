# Pocket IPA Studio

A secure, source-first iOS project and IPA inspection/build workspace.

> Status: initial scaffold. The API provides health checks and safe IPA metadata inspection. The iOS client and build workflow are starter foundations. Apple signing is not enabled until valid credentials and a matching provisioning profile are configured securely as GitHub Actions secrets.

## Layout

- `backend/` — FastAPI service, mobile-friendly upload/inspection console, and Dockerfile.
- `ios/` — SwiftUI starter application generated with XcodeGen.
- `.github/workflows/` — macOS workflow for an unsigned build artifact.
- `docs/` — setup and security guidance.

## Run the API

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export API_TOKEN='replace-with-a-long-random-secret'
uvicorn app.main:app --reload
```

Set `API_TOKEN` before starting the API. Open `/` for the mobile web console. The inspection endpoint requires `Authorization: Bearer <API_TOKEN>` and enforces a configurable upload limit. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for container deployment.

## iOS build

The `Build iOS (unsigned)` workflow uses GitHub-hosted macOS, installs XcodeGen, generates the Xcode project, builds without signing, and uploads an IPA artifact. An unsigned IPA is for build verification and is not installable on a normal iPhone. Device installation requires a valid Apple certificate and matching provisioning profile.

Read [docs/SECURITY.md](docs/SECURITY.md) before exposing the API publicly.
