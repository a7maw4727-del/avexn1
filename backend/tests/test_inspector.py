import plistlib
import struct
import zipfile
from io import BytesIO

import pytest
from fastapi.testclient import TestClient

from app.main import app, inspect_ipa_bytes, inspect_ipa_stream

client = TestClient(app)


def make_ipa(info: dict, executable: bytes = b"fake executable") -> bytes:
    output = BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("Payload/Demo.app/Info.plist", plistlib.dumps(info))
        archive.writestr("Payload/Demo.app/Demo", executable)
    return output.getvalue()


def test_extracts_basic_app_metadata():
    result = inspect_ipa_bytes(make_ipa({
        "CFBundleIdentifier": "com.example.demo",
        "CFBundleName": "Demo",
        "CFBundleShortVersionString": "1.2",
        "CFBundleVersion": "7",
        "MinimumOSVersion": "16.0",
    }))
    assert result["bundle_id"] == "com.example.demo"
    assert result["version"] == "1.2"
    assert result["build_number"] == "7"


def test_streaming_inspector_matches_bytes_inspector():
    payload = make_ipa({"CFBundleIdentifier": "com.example.demo"})
    assert inspect_ipa_stream(BytesIO(payload)) == inspect_ipa_bytes(payload)


def test_rejects_non_zip():
    with pytest.raises(ValueError, match="Invalid"):
        inspect_ipa_bytes(b"not a zip archive")


def test_rejects_zip_without_app_info():
    output = BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("hello.txt", "not an ipa")
    with pytest.raises(ValueError, match="Info.plist"):
        inspect_ipa_bytes(output.getvalue())


def test_rejects_invalid_plist():
    output = BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("Payload/Demo.app/Info.plist", b"not a plist")
    with pytest.raises(ValueError, match="Info.plist is invalid"):
        inspect_ipa_bytes(output.getvalue())


def test_rejects_unsafe_archive_path():
    output = BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("../escape.txt", "bad")
        archive.writestr("Payload/Demo.app/Info.plist", plistlib.dumps({"CFBundleIdentifier": "x"}))
    with pytest.raises(ValueError, match="unsafe"):
        inspect_ipa_bytes(output.getvalue())


def test_rejects_archive_with_too_many_entries(monkeypatch):
    import app.main as module

    payload = make_ipa({"CFBundleIdentifier": "x"})
    monkeypatch.setattr(module, "MAX_ZIP_ENTRIES", 1)
    with pytest.raises(ValueError, match="too many"):
        inspect_ipa_bytes(payload)


def test_health_and_mobile_console():
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    page = client.get("/")
    assert page.status_code == 200
    assert "Pocket IPA Studio" in page.text


def test_inspection_requires_bearer_token(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "test-secret")
    response = client.post(
        "/v1/ipa/inspect",
        files={"file": ("demo.ipa", b"not zip", "application/octet-stream")},
    )
    assert response.status_code == 401


def test_inspection_rejects_missing_server_token(monkeypatch):
    monkeypatch.delenv("API_TOKEN", raising=False)
    response = client.post(
        "/v1/ipa/inspect",
        headers={"Authorization": "Bearer test-secret"},
        files={"file": ("demo.ipa", b"not zip", "application/octet-stream")},
    )
    assert response.status_code == 503


def test_inspection_endpoint_accepts_valid_token(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "test-secret")
    payload = make_ipa({
        "CFBundleIdentifier": "com.example.demo",
        "CFBundleName": "Demo",
        "CFBundleShortVersionString": "1.0",
    })
    response = client.post(
        "/v1/ipa/inspect",
        headers={"Authorization": "Bearer test-secret"},
        files={"file": ("demo.ipa", payload, "application/octet-stream")},
    )
    assert response.status_code == 200
    assert response.json()["inspection"]["bundle_id"] == "com.example.demo"
    assert response.json()["size_bytes"] == len(payload)


def test_inspection_rejects_wrong_extension(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "test-secret")
    response = client.post(
        "/v1/ipa/inspect",
        headers={"Authorization": "Bearer test-secret"},
        files={"file": ("demo.zip", b"not zip", "application/octet-stream")},
    )
    assert response.status_code == 415


def test_inspection_enforces_upload_limit(monkeypatch):
    import app.main as module

    monkeypatch.setenv("API_TOKEN", "test-secret")
    monkeypatch.setattr(module, "MAX_UPLOAD_BYTES", 4)
    response = client.post(
        "/v1/ipa/inspect",
        headers={"Authorization": "Bearer test-secret"},
        files={"file": ("demo.ipa", b"12345", "application/octet-stream")},
    )
    assert response.status_code == 413


def test_detects_arm64_macho_executable():
    payload = make_ipa(
        {
            "CFBundleIdentifier": "com.example.demo",
            "CFBundleExecutable": "Demo",
        },
        bytes([0xCF, 0xFA, 0xED, 0xFE]) + struct.pack("<I", 0x0100000C) + bytes(32),
    )
    result = inspect_ipa_bytes(payload)
    assert result["executable_architectures"] == ["arm64"]



def test_raw_upload_endpoint_accepts_valid_token(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "test-secret")
    payload = make_ipa({"CFBundleIdentifier": "com.example.raw"})
    response = client.post(
        "/v1/ipa/inspect-raw",
        headers={
            "Authorization": "Bearer test-secret",
            "X-Filename": "demo.ipa",
            "Content-Type": "application/octet-stream",
        },
        content=payload,
    )
    assert response.status_code == 200
    assert response.json()["filename"] == "demo.ipa"
    assert response.json()["inspection"]["bundle_id"] == "com.example.raw"


def test_raw_upload_endpoint_enforces_upload_limit(monkeypatch):
    import app.main as module

    monkeypatch.setenv("API_TOKEN", "test-secret")
    monkeypatch.setattr(module, "MAX_UPLOAD_BYTES", 4)
    response = client.post(
        "/v1/ipa/inspect-raw",
        headers={
            "Authorization": "Bearer test-secret",
            "X-Filename": "demo.ipa",
            "Content-Type": "application/octet-stream",
        },
        content=b"12345",
    )
    assert response.status_code == 413


def test_raw_upload_endpoint_rejects_non_ipa_filename(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "test-secret")
    response = client.post(
        "/v1/ipa/inspect-raw",
        headers={
            "Authorization": "Bearer test-secret",
            "X-Filename": "demo.zip",
            "Content-Type": "application/octet-stream",
        },
        content=b"anything",
    )
    assert response.status_code == 415


def test_authenticated_connection_check(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "test-secret")
    ok = client.get("/v1/auth/check", headers={"Authorization": "Bearer test-secret"})
    assert ok.status_code == 200
    assert ok.json()["authenticated"] == "true"
    denied = client.get("/v1/auth/check", headers={"Authorization": "Bearer wrong"})
    assert denied.status_code == 401
