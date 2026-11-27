# Deploying the Pocket IPA Studio API

The repository contains a Docker image definition for the API and its mobile web console.

## Run locally or on a container host

Build from the `backend/` directory:

```bash
docker build -t pocket-ipa-studio-api .
docker run --rm -p 8000:8000 \
  -e API_TOKEN='use-a-long-random-secret' \
  -e MAX_UPLOAD_BYTES=262144000 \
  pocket-ipa-studio-api
```

Open `http://localhost:8000/` for the web console and `http://localhost:8000/health` for its health check. For any internet-facing deployment, terminate HTTPS at a trusted reverse proxy or hosting platform. Set `API_TOKEN` as a private environment secret, not in source control. Do not expose the service over plain HTTP on a public network.

## Current deployment limitations

- The starter API uses one shared bearer token, not per-user accounts or quotas.
- Uploads are processed in memory and are not retained as projects or downloadable artifacts.
- A hosting provider's request-size and execution-time limits may be lower than the API's configured upload limit.
- Use a persistent job queue and isolated object storage before accepting uploads from multiple public users.
- Do not deploy publicly until authentication, rate limiting, abuse controls, and operational monitoring are in place.
