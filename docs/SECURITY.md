# Security notes

- Never commit `.env`, bearer tokens, Apple `.p12`/`.pfx` certificates, or `.mobileprovision` profiles.
- Keep the API behind HTTPS and an authenticated reverse proxy. The starter API uses one bearer token; it is not multi-user authentication and should not be exposed as a public production service as-is.
- Uploads are read into memory with a strict byte cap. ZIP entries are inspected without extracting them to disk, and traversal paths are rejected.
- IPA inspection reads static `Info.plist` metadata only. It does not prove that an app is safe, correctly signed, installable, or free of malware.
- Do not execute binaries or scripts from uploaded archives. Do not pass uploaded filenames to a shell.
- For signing, add secrets only in the repository's Actions secrets. Never put certificate bytes or passwords in source, workflow logs, artifacts, or chat.
- The initial macOS workflow produces an unsigned test artifact. Real device distribution needs valid signing assets and explicit signing configuration.
