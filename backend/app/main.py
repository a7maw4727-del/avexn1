from __future__ import annotations

import hmac
import os
import plistlib
import struct
import tempfile
import zipfile
from io import BytesIO
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO

from fastapi import Depends, FastAPI, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

app = FastAPI(title="Pocket IPA Studio API", version="0.3.0")
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", str(500 * 1024 * 1024)))
MAX_ZIP_ENTRIES = 20_000
MAX_UNCOMPRESSED_BYTES = 1024 * 1024 * 1024
MAX_PLIST_BYTES = 4 * 1024 * 1024


def require_token(authorization: str | None = Header(default=None)) -> None:
    expected = os.getenv("API_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="API_TOKEN is not configured")
    supplied = authorization.removeprefix("Bearer ") if authorization else ""
    if not authorization or not authorization.startswith("Bearer ") or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Invalid bearer token")


@app.get("/")
def home() -> FileResponse:
    return FileResponse(Path(__file__).with_name("index.html"), media_type="text/html")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "pocket-ipa-studio", "version": app.version}


@app.get("/v1/auth/check", dependencies=[Depends(require_token)])
def check_auth() -> dict[str, str]:
    return {"status": "ok", "authenticated": "true", "service": "pocket-ipa-studio"}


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
    if not executable_path or not _safe_member(executable_path):
        return []
    try:
        with archive.open(executable_path) as executable:
            header = executable.read(8)
            if len(header) < 8:
                return []
            magic = header[:4]
            thin_endian = {
                b"\xcf\xfa\xed\xfe": "<",
                b"\xfe\xed\xfa\xcf": ">",
                b"\xce\xfa\xed\xfe": "<",
                b"\xfe\xed\xfa\xce": ">",
            }
            if magic in thin_endian:
                return [_cpu_name(struct.unpack(thin_endian[magic] + "I", header[4:8])[0])]
            fat_endian = {
                b"\xca\xfe\xba\xbe": (">", 20),
                b"\xbe\xba\xfe\xca": ("<", 20),
                b"\xca\xfe\xba\xbf": (">", 32),
                b"\xbf\xba\xfe\xca": ("<", 32),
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
    except (KeyError, OSError, RuntimeError, zipfile.BadZipFile, struct.error):
        return []


def inspect_ipa_stream(source: BinaryIO) -> dict[str, Any]:
    try:
        with zipfile.ZipFile(source) as archive:
            entries = archive.infolist()
            if not entries:
                raise ValueError("The archive is empty")
            if len(entries) > MAX_ZIP_ENTRIES:
                raise ValueError("Archive contains too many entries")
            if any(not _safe_member(item.filename) for item in entries):
                raise ValueError("Archive contains an unsafe path")
            if sum(item.file_size for item in entries) > MAX_UNCOMPRESSED_BYTES:
                raise ValueError("Archive expands beyond the inspection safety limit")

            plist_names = [item.filename for item in entries if item.filename.endswith(".app/Info.plist")]
            if not plist_names:
                raise ValueError("No .app/Info.plist was found; this may not be a valid IPA")
            if len(plist_names) > 1:
                raise ValueError("Multiple app Info.plist files found; ambiguous IPA")

            plist_info = archive.getinfo(plist_names[0])
            if plist_info.file_size > MAX_PLIST_BYTES:
                raise ValueError("App Info.plist is unexpectedly large")
            try:
                info = plistlib.loads(archive.read(plist_names[0]))
            except Exception as exc:
                raise ValueError("App Info.plist is invalid or unreadable") from exc
            if not isinstance(info, dict):
                raise ValueError("App Info.plist does not contain a dictionary")

            app_prefix = plist_names[0][:-len("Info.plist")]
            app_files = [item.filename for item in entries if item.filename.startswith(app_prefix)]
            framework_prefix = app_prefix + "Frameworks/"
            frameworks = sorted({
                name[len(framework_prefix):].split("/")[0]
                for name in app_files
                if name.startswith(framework_prefix) and "/" in name[len(framework_prefix):]
            })
            executable_name = info.get("CFBundleExecutable")
            executable_path = f"{app_prefix}{executable_name}" if isinstance(executable_name, str) and executable_name else None

            return {
                "bundle_id": info.get("CFBundleIdentifier"),
                "display_name": info.get("CFBundleDisplayName") or info.get("CFBundleName"),
                "version": info.get("CFBundleShortVersionString"),
                "build_number": info.get("CFBundleVersion"),
                "minimum_os": info.get("MinimumOSVersion"),
                "supported_platforms": info.get("CFBundleSupportedPlatforms", []),
                "app_file_count": len(app_files),
                "embedded_frameworks": frameworks,
                "executable_architectures": _macho_architectures(archive, executable_path),
                "note": "Static metadata only. This does not verify signatures, entitlements, runtime behavior, or source code.",
            }
    except ValueError:
        raise
    except (zipfile.BadZipFile, zipfile.LargeZipFile, KeyError, RuntimeError, OSError) as exc:
        raise ValueError("Invalid or unreadable IPA archive") from exc


def inspect_ipa_bytes(data: bytes) -> dict[str, Any]:
    return inspect_ipa_stream(BytesIO(data))


@app.post("/v1/ipa/inspect", dependencies=[Depends(require_token)])
async def inspect_ipa(file: UploadFile = File(...)) -> dict[str, Any]:
    if not file.filename or not file.filename.lower().endswith(".ipa"):
        raise HTTPException(status_code=415, detail="Upload a file with the .ipa extension")

    size = file.size
    if size is None:
        await file.seek(0)
        file.file.seek(0, 2)
        size = file.file.tell()
    if size <= 0:
        raise HTTPException(status_code=422, detail="The uploaded IPA is empty")
    if size > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"Upload exceeds {MAX_UPLOAD_BYTES} bytes")

    try:
        await file.seek(0)
        metadata = inspect_ipa_stream(file.file)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    finally:
        await file.close()

    return {"filename": Path(file.filename).name, "size_bytes": size, "inspection": metadata}

@app.post("/v1/ipa/inspect-raw", dependencies=[Depends(require_token)])
async def inspect_ipa_raw(
    request: Request,
    x_filename: str = Header(default="upload.ipa", alias="X-Filename"),
) -> dict[str, Any]:
    filename = x_filename.replace(chr(92), "/").rsplit("/", 1)[-1]
    if not filename.lower().endswith(".ipa"):
        raise HTTPException(status_code=415, detail="Upload a file with the .ipa extension")

    size = 0
    with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode="w+b") as temporary:
        try:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail=f"Upload exceeds {MAX_UPLOAD_BYTES} bytes")
                temporary.write(chunk)
            if size == 0:
                raise HTTPException(status_code=422, detail="The uploaded IPA is empty")
            temporary.seek(0)
            metadata = inspect_ipa_stream(temporary)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    return {"filename": filename, "size_bytes": size, "inspection": metadata}
