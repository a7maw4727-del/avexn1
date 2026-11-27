# Roadmap

## Foundation (committed)

- FastAPI health endpoint and authenticated IPA metadata inspection.
- Upload byte limit and ZIP path validation without extracting archive contents.
- Python tests and a manually triggered macOS unsigned iOS build workflow.
- SwiftUI starter screen generated through XcodeGen.

## Next milestones

1. Add durable, per-user upload/job storage and authentication before public deployment.
2. Add a mobile-friendly web console for uploads, job status, and artifact downloads.
3. Expand static IPA analysis: architectures, linked frameworks, entitlements, embedded profile metadata, and signature verification with explicit limitations.
4. Add source-project validation and reproducible Xcode build configuration.
5. Add optional Apple signing using repository Actions secrets and matching profiles; never store signing material in Git.
6. Connect an AI provider only after the user chooses a provider and credentials are configured. No AI editing is currently wired.

IPA files contain compiled application code. Meaningful source-level edits require the original source project; inspection alone cannot reconstruct it.
