# Deploying the Pocket IPA Studio API

The API and mobile web console are in `backend/`. The repository includes a Dockerfile for a container host.

## Run with Docker

From the `backend/` directory:

```bash
docker build -t pocket-ipa-studio-api .
docker run --rm -p 8000:8000 \
  -e API_TOKEN='use-a-long-random-secret' \
  -e MAX_UPLOAD_BYTES=262144000 \
  pocket-ipa-studio-api
```

Check `/health`. The web console is at `/`; the protected inspection endpoint is `POST /v1/ipa/inspect`.

## Connect the iOS app

1. Deploy the container to a host that provides HTTPS.
2. Set `API_TOKEN` as a private environment variable on the host. Use a long random secret; never commit it to GitHub or paste it into chat.
3. Confirm `https://YOUR-HOST/health` returns a healthy status.
4. In Pocket IPA Studio, enter the HTTPS base address (not the endpoint path) and the same token.
5. Select an IPA and tap **Upload and inspect IPA**.

The iOS app appends `/v1/ipa/inspect-raw` and streams the original file directly; the web console posts multipart data to `/v1/ipa/inspect`. Both endpoints use the same bearer token. The API accepts files up to 250 MiB by default; set `MAX_UPLOAD_BYTES` to a lower value if the host has a smaller request limit.

## Production limitations

- The API currently uses one shared bearer token, not individual user accounts, roles, or quotas.
- There is no rate limiting or abuse monitoring in this starter service. Add these at the hosting/reverse-proxy layer before exposing it broadly.
- Uploads are inspected in place and are not retained as projects or downloadable files.
- The API inspects static metadata only. It does not verify code signatures, provisioning profiles, entitlements, malware, runtime behavior, or source code.
- Confirm the host's request-body, execution-time, memory, and temporary-storage limits before relying on 250 MiB uploads.
- Never execute code from uploaded archives. Keep the API behind HTTPS and keep `API_TOKEN` private.
