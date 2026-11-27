import plistlib
import struct
import zipfile
from io import BytesIO

import pytest

from app.main import inspect_ipa_bytes


def make_ipa(info: dict) -> bytes:
    output = BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("Payload/Demo.app/Info.plist", plistlib.dumps(info))
        archive.writestr("Payload/Demo.app/Demo", b"fake executable for metadata test")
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


def test_rejects_non_zip():
    with pytest.raises(ValueError, match="Invalid"):
        inspect_ipa_bytes(b"not a zip archive")


def test_rejects_zip_without_app_info():
    output = BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("hello.txt", "not an ipa")
    with pytest.raises(ValueError, match="Info.plist"):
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
    output = BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("Payload/Demo.app/Info.plist", plistlib.dumps({"CFBundleIdentifier": "x"}))
        archive.writestr("Payload/Demo.app/a", b"x")
    monkeypatch.setattr(module, "MAX_ZIP_ENTRIES", 1)
    with pytest.raises(ValueError, match="too many"):
        inspect_ipa_bytes(output.getvalue())


from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_and_mobile_console():
    assert client.get("/health").json()["status"] == "ok"
    page = client.get("/")
    assert page.status_code == 200
    assert "Pocket IPA Studio" in page.text


def test_inspection_requires_bearer_token(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "test-secret")
    response = client.post("/v1/ipa/inspect", files={"file": ("demo.ipa", b"not zip", "application/octet-stream")})
    assert response.status_code == 401


def test_inspection_endpoint_accepts_valid_token(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "test-secret")
    output = BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("Payload/Demo.app/Info.plist", plistlib.dumps({
            "CFBundleIdentifier": "com.example.demo",
            "CFBundleName": "Demo",
            "CFBundleShortVersionString": "1.0",
        }))
    response = client.post(
        "/v1/ipa/inspect",
        headers={"Authorization": "Bearer test-secret"},
        files={"file": ("demo.ipa", output.getvalue(), "application/octet-stream")},
    )
    assert response.status_code == 200
    assert response.json()["inspection"]["bundle_id"] == "com.example.demo"


def test_detects_arm64_macho_executable():
    output = BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("Payload/Demo.app/Info.plist", plistlib.dumps({
            "CFBundleIdentifier": "com.example.demo",
            "CFBundleExecutable": "Demo",
        }))
        archive.writestr(
            "Payload/Demo.app/Demo",
            bytes([0xCF, 0xFA, 0xED, 0xFE]) + struct.pack("<I", 0x0100000C) + bytes(32),
        )
    result = inspect_ipa_bytes(output.getvalue())
    assert result["executable_architectures"] == ["arm64"]
