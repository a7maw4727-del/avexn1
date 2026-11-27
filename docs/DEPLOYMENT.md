# Deploying the Pocket IPA Studio API

The API and mobile web console are in `backend/`. This repository includes a Dockerfile and a Caddy reverse proxy for HTTPS.

## One-time server deployment

1. Point a domain's DNS A record to your Linux server's public IPv4 address.
2. Install Docker Engine and the Docker Compose plugin on that server.
3. Copy the `backend/` directory, `docker-compose.yml`, and `Caddyfile` to the server.
4. Create a private `.env` file beside `docker-compose.yml`:

```dotenv
DOMAIN=api.your-domain.example
API_TOKEN=replace-with-a-long-random-secret
```

Use a long random token. Keep `.env` private and never commit it to GitHub or paste it into chat.
5. Open inbound TCP ports 80 and 443 in the server firewall/security group.
6. Run:

```bash
docker compose up -d --build
```

Caddy obtains and renews the HTTPS certificate automatically after DNS and ports are correct.

## Connect the iOS app

Enter `https://YOUR-DOMAIN` and the same `API_TOKEN` in Pocket IPA Studio. Tap **Test server connection**. The test calls `GET /v1/auth/check`, so it verifies both server reachability and the bearer token. Then choose an IPA and tap **Upload and inspect IPA**.

## Upload limits

The app and API default to 500 MiB (524,288,000 bytes). The native iOS client sends the original IPA as a streamed raw request body to `POST /v1/ipa/inspect-raw`; it does not create another full-size temporary copy on the phone. The API streams the body to a spooled temporary file and enforces the same byte limit. Caddy is configured to permit request bodies up to 500 MB and to allow long uploads.

The browser console uses multipart upload at `POST /v1/ipa/inspect`; it also follows the API's 500 MiB limit. Device network quality, available server disk space, and hosting-provider ingress limits can still affect very large uploads.

## Security and scope

- The API uses one shared bearer token, not individual user accounts, roles, or quotas.
- Keep the API behind HTTPS. Restrict access to the host and monitor disk usage.
- Uploads are inspected and discarded; they are not retained as projects or downloadable files.
- The API reports static IPA metadata only. It does not verify signatures, provisioning profiles, entitlements, malware, runtime behavior, or source code.
- Never execute code from uploaded archives.
