from __future__ import annotations

import os
import plistlib
import struct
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
    return not path.is_absolute() and ".." not in path.parts and chr(92) not in name


def _cpu_name(cpu_type: int) -> str:
    names = {
        7: "i386",
        12: "arm",
        18: "ppc",
        0x01000007: "x86_64",
        0x0100000C: "arm64",
        0x01000012: "ppc64",
    }
    return names.get(cpu_type, f"cpu_type_{cpu_type:#x}")


def _macho_architectures(archive: zipfile.ZipFile, executable_path: str | None) -> list[str]:
    if not executable_path:
        return []
    try:
        with archive.open(executable_path) as executable:
            header = executable.read(8)
            if len(header) < 8:
                return []
            magic = header[:4]
            thin_endian = {
                b"\\xcf\\xfa\\xed\\xfe": "<",
                b"\\xfe\\xed\\xfa\\xcf": ">",
                b"\\xce\\xfa\\xed\\xfe": "<",
                b"\\xfe\\xed\\xfa\\xce": ">",
            }
            if magic in thin_endian:
                return [_cpu_name(struct.unpack(thin_endian[magic] + "I", header[4:8])[0])]
            fat_endian = {
                b"\\xca\\xfe\\xba\\xbe": (">", 20),
                b"\\xbe\\xba\\xfe\\xca": ("<", 20),
                b"\\xca\\xfe\\xba\\xbf": (">", 32),
                b"\\xbf\\xba\\xfe\\xca": ("<", 32),
            }
            if magic not in fat_endian:
                return []
            endian, record_size = fat_endian[magic]
            count = struct.unpack(endian + "I", header[4:8])[0]
            if count > 32:
                return []
            records = executable.read(count * record_size)
            if len(records) < count * record_size:
                return []
            names = []
            for index in range(count):
                start = index * record_size
                cpu_type = struct.unpack(endian + "I", records[start:start + 4])[0]
                names.append(_cpu_name(cpu_type))
            return sorted(set(names))
    except (KeyError, OSError, RuntimeError, zipfile.BadZipFile):
        return []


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
                "executable_architectures": _macho_architectures(archive, f"{app_prefix}{info.get('CFBundleExecutable')}" if info.get("CFBundleExecutable") else None),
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
