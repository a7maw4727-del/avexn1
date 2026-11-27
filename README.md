# Pocket IPA Studio

Pocket IPA Studio is an iOS IPA metadata-inspection client with a FastAPI backend.

## What works in this version

- Choose a local `.ipa` file through the iOS Files picker.
- Save the HTTPS API address on the device and securely store the bearer token in the iOS Keychain.
- Test both API reachability and bearer-token authentication.
- Upload IPA files up to 500 MiB (524,288,000 bytes) directly from the original file URL using a raw streamed request.
- Inspect bundle ID, app name, version, build number, minimum iOS version, supported platforms, embedded frameworks, and Mach-O architectures.

## Deployment required

The API must be deployed before the iOS Upload button can complete a real upload. Follow [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). The included Docker Compose + Caddy setup provides HTTPS when a domain points to the server and ports 80/443 are reachable.

## Scope

The app does not modify, patch, sign, or rebuild IPA files. The API performs static metadata inspection only; it does not verify signatures, provisioning profiles, entitlements, malware, runtime behavior, or source code.

## Build iOS

Run the **Build iOS (unsigned)** workflow from GitHub Actions. A valid Apple certificate and matching provisioning profile are required for normal iPhone installation.
