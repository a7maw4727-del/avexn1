from __future__ import annotations

import os
import plistlib
import zipfile
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import Any

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse

app = FastAPI(title="Pocket IPA Studio API", version="0.2.0")
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", str(250 * 1024 * 1024)))
MAX_ZIP_ENTRIES = 20_000
MAX_UNCOMPRESSED_BYTES = 1024 * 1024 * 1024
MAX_PLIST_BYTES = 4 * 1024 * 1024


def require_token(authorization: str | None = Header(default=None)) -> None:
    expected = os.getenv("API_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="API_TOKEN is not configured")
    if authorization != f"Bearer {expected}":
        raise HTTPException(status_code=401, detail="Invalid bearer token")


@app.get("/")
def home() -> FileResponse:
    return FileResponse(Path(__file__).with_name("index.html"), media_type="text/html")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "pocket-ipa-studio"}


def _safe_member(name: str) -> bool:
    path = PurePosixPath(name)
    return not path.is_absolute() and ".." not in path.parts and "\\\\" not in name and not name.startswith("\\\\")


def inspect_ipa_bytes(data: bytes) -> dict[str, Any]:
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive:
            entries = archive.infolist()
            if not entries:
                raise ValueError("The archive is empty")
            if len(entries) > MAX_ZIP_ENTRIES:
                raise ValueError("Archive contains too many entries")
            if any(not _safe_member(item.filename) for item in entries):
                raise ValueError("Archive contains an unsafe path")
            if sum(item.file_size for item in entries) > MAX_UNCOMPRESSED_BYTES:
                raise ValueError("Archive expands beyond the inspection safety limit")
            plist_names = [n for n in archive.namelist() if n.endswith(".app/Info.plist")]
            if not plist_names:
                raise ValueError("No .app/Info.plist was found; this may not be a valid IPA")
            if len(plist_names) > 1:
                raise ValueError("Multiple app Info.plist files found; ambiguous IPA")
            plist_info = archive.getinfo(plist_names[0])
            if plist_info.file_size > MAX_PLIST_BYTES:
                raise ValueError("App Info.plist is unexpectedly large")
            info = plistlib.loads(archive.read(plist_names[0]))
            if not isinstance(info, dict):
                raise ValueError("App Info.plist does not contain a dictionary")
            app_prefix = plist_names[0][:-len("Info.plist")]
            app_files = [n for n in archive.namelist() if n.startswith(app_prefix)]
            frameworks = sorted({
                n[len(app_prefix + "Frameworks/"):].split("/")[0]
                for n in app_files
                if n.startswith(app_prefix + "Frameworks/") and len(n[len(app_prefix + "Frameworks/"):].split("/")) > 1
            })
            return {
                "bundle_id": info.get("CFBundleIdentifier"),
                "display_name": info.get("CFBundleDisplayName") or info.get("CFBundleName"),
                "version": info.get("CFBundleShortVersionString"),
                "build_number": info.get("CFBundleVersion"),
                "minimum_os": info.get("MinimumOSVersion"),
                "supported_platforms": info.get("CFBundleSupportedPlatforms", []),
                "app_file_count": len(app_files),
                "embedded_frameworks": frameworks,
                "note": "Static metadata only. This does not verify signatures, entitlements, runtime behavior, or source code.",
            }
    except (zipfile.BadZipFile, zipfile.LargeZipFile, plistlib.InvalidFileException, KeyError, RuntimeError, OSError) as exc:
        raise ValueError("Invalid or unreadable IPA archive") from exc


@app.post("/v1/ipa/inspect", dependencies=[Depends(require_token)])
async def inspect_ipa(file: UploadFile = File(...)) -> dict[str, Any]:
    if not file.filename or not file.filename.lower().endswith(".ipa"):
        raise HTTPException(status_code=415, detail="Upload a file with the .ipa extension")
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"Upload exceeds {MAX_UPLOAD_BYTES} bytes")
    try:
        metadata = inspect_ipa_bytes(data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"filename": file.filename, "size_bytes": len(data), "inspection": metadata}
