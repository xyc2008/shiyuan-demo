from __future__ import annotations

import struct

import httpx
import pytest

from app.config import Settings, get_settings
from app.services import asr as asr_service

ENABLED = dict(
    asr_enabled=True,
    asr_provider="openai",
    asr_api_key="asr-test-key",
    asr_base_url="https://asr.test/v1",
    asr_model="whisper-1",
    asr_language="zh",
    asr_max_bytes=200_000,
    asr_max_seconds=5,
    asr_max_retries=1,
)


def make_wav(duration_ms: int = 1000, byte_rate: int = 16000) -> bytes:
    data_size = byte_rate * duration_ms // 1000
    fmt = struct.pack("<4sIHHIIHH", b"fmt ", 16, 1, 1, 16000, byte_rate, 2, 16)
    data = b"\x00" * data_size
    body = b"WAVE" + fmt + b"data" + struct.pack("<I", len(data)) + data
    return b"RIFF" + struct.pack("<I", len(body)) + body


def post_audio(client, auth, payload: bytes | None, name: str = "wish.wav", mime: str = "audio/wav"):
    files = {"file": (name, payload, mime)} if payload is not None else None
    return client.post("/api/v1/asr/transcriptions", files=files, headers=auth)


def enable_asr(monkeypatch, **overrides) -> None:
    values = {**ENABLED, **overrides}
    settings = Settings(**values)
    monkeypatch.setattr(asr_service, "get_settings", lambda: settings)


REAL_TRANSCRIBE = asr_service.transcribe


def mock_asr(monkeypatch, handler) -> None:
    def fake(audio_bytes, *, filename, mime):
        return REAL_TRANSCRIBE(audio_bytes, filename=filename, mime=mime, transport=httpx.MockTransport(handler))

    monkeypatch.setattr(asr_service, "transcribe", fake)


def test_sniff_audio_formats():
    assert asr_service.sniff_audio(make_wav()) == ("audio/wav", "wav")
    assert asr_service.sniff_audio(b"\x00\x00\x00\x18ftypM4A ") == ("audio/mp4", "m4a")
    assert asr_service.sniff_audio(b"\x00\x00\x00\x18ftyp3gp4") == ("audio/3gpp", "3gp")
    assert asr_service.sniff_audio(b"ID3\x04\x00") == ("audio/mpeg", "mp3")
    assert asr_service.sniff_audio(b"\xff\xfb\x90\x00") == ("audio/mpeg", "mp3")
    assert asr_service.sniff_audio(b"OggS\x00\x02") == ("audio/ogg", "ogg")
    assert asr_service.sniff_audio(b"#!AMR\n") == ("audio/amr", "amr")
    assert asr_service.sniff_audio(b"\x1a\x45\xdf\xa3\x9f") == ("audio/webm", "webm")
    assert asr_service.sniff_audio(b"not audio at all") is None
    assert asr_service.sniff_audio(b"") is None


def test_parse_wav_duration_ms():
    assert asr_service.parse_wav_duration_ms(make_wav(1000)) == 1000
    assert asr_service.parse_wav_duration_ms(make_wav(2500)) == 2500
    assert asr_service.parse_wav_duration_ms(b"RIFFxxxxWAVE") is None
    assert asr_service.parse_wav_duration_ms(b"not a wav") is None


def test_asr_configured_rules():
    assert asr_service.asr_configured(Settings()) is False
    assert asr_service.asr_configured(Settings(asr_enabled=False, asr_provider="openai", asr_api_key="k")) is False
    assert asr_service.asr_configured(Settings(asr_enabled=True, asr_provider="disabled")) is False
    assert asr_service.asr_configured(Settings(asr_enabled=True, asr_provider="openai")) is False
    assert (
        asr_service.asr_configured(Settings(asr_enabled=True, asr_provider="openai", asr_api_key="k"))
        is True
    )
    local = Settings(asr_enabled=True, asr_provider="local")
    assert asr_service.asr_configured(local) is True
    custom_no_base = Settings(asr_enabled=True, asr_provider="custom")
    assert asr_service.asr_configured(custom_no_base) is False
    custom = Settings(
        asr_enabled=True, asr_provider="custom", asr_base_url="http://asr.local/v1", asr_model="w"
    )
    assert asr_service.asr_configured(custom) is True
    silicon = Settings(asr_enabled=True, asr_provider="siliconflow", asr_api_key="k")
    assert asr_service.asr_configured(silicon) is True


def test_transcribe_service_sends_multipart_and_retries(monkeypatch):
    monkeypatch.setattr(asr_service, "get_settings", lambda: Settings(**ENABLED))
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(503, json={"error": "busy"})
        return httpx.Response(200, json={"text": " 我想在阳台养花 "})

    result = asr_service.transcribe(
        make_wav(500),
        filename="voice.wav",
        mime="audio/wav",
        transport=httpx.MockTransport(handler),
    )
    assert len(calls) == 2
    first = calls[0]
    assert str(first.url) == "https://asr.test/v1/audio/transcriptions"
    assert first.headers["authorization"] == "Bearer asr-test-key"
    body = first.read().decode("utf-8", errors="ignore")
    assert "whisper-1" in body
    assert "voice.wav" in body
    assert 'name="file"' in body
    assert result.text == "我想在阳台养花"
    assert result.provider == "openai"
    assert result.model == "whisper-1"


def test_transcribe_service_does_not_retry_4xx_or_empty(monkeypatch):
    monkeypatch.setattr(asr_service, "get_settings", lambda: Settings(**ENABLED))
    calls = []

    def bad_request(_request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(400, json={"error": "bad"})

    with pytest.raises(asr_service.AsrProviderError) as exc:
        asr_service.transcribe(
            make_wav(300), filename="voice.wav", mime="audio/wav", transport=httpx.MockTransport(bad_request)
        )
    assert exc.value.code == "ASR_HTTP_400"
    assert len(calls) == 1

    def empty(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"text": "   "})

    with pytest.raises(asr_service.AsrEmptyTranscript):
        asr_service.transcribe(
            make_wav(300), filename="voice.wav", mime="audio/wav", transport=httpx.MockTransport(empty)
        )

    def broken(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route")

    with pytest.raises(asr_service.AsrProviderError) as exc:
        asr_service.transcribe(
            make_wav(300), filename="voice.wav", mime="audio/wav", transport=httpx.MockTransport(broken)
        )
    assert exc.value.code == "ASR_UNREACHABLE"


def test_transcribe_service_not_configured(monkeypatch):
    monkeypatch.setattr(asr_service, "get_settings", lambda: Settings())
    with pytest.raises(asr_service.AsrNotConfigured):
        asr_service.transcribe(b"abc", filename="voice.wav", mime="audio/wav")


def test_asr_api_requires_token(client):
    response = client.post("/api/v1/asr/transcriptions")
    assert response.status_code == 401


def test_asr_api_validation_errors(client, auth, monkeypatch):
    enable_asr(monkeypatch)

    no_file = post_audio(client, auth, None)
    assert no_file.status_code == 422
    assert no_file.json()["error"]["code"] == "ASR_EMPTY_FILE"

    empty = post_audio(client, auth, b"")
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "ASR_EMPTY_FILE"

    garbage = post_audio(client, auth, b"this is not audio", "wish.txt", "text/plain")
    assert garbage.status_code == 422
    assert garbage.json()["error"]["code"] == "ASR_UNSUPPORTED_FORMAT"

    huge = post_audio(client, auth, b"ID3" + b"\x00" * 200_001, "wish.mp3", "audio/mpeg")
    assert huge.status_code == 413
    assert huge.json()["error"]["code"] == "ASR_FILE_TOO_LARGE"

    too_long = post_audio(client, auth, make_wav(6000))
    assert too_long.status_code == 422
    assert too_long.json()["error"]["code"] == "ASR_AUDIO_TOO_LONG"
    assert "5" in too_long.json()["error"]["message"]


def test_asr_api_success_and_no_disk_write(client, auth, monkeypatch):
    enable_asr(monkeypatch)
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["auth"] = request.headers.get("authorization")
        return httpx.Response(200, json={"text": "我想学养花"})

    mock_asr(monkeypatch, handler)
    upload_dir = get_settings().upload_dir
    before = sorted(upload_dir.glob("**/*")) if upload_dir.exists() else []

    response = post_audio(client, auth, make_wav(1000))
    assert response.status_code == 200
    body = response.json()
    assert body == {"text": "我想学养花", "provider": "openai", "model": "whisper-1"}
    assert captured["auth"] == "Bearer asr-test-key"

    after = sorted(upload_dir.glob("**/*")) if upload_dir.exists() else []
    assert before == after


def test_asr_api_provider_failures(client, auth, monkeypatch):
    enable_asr(monkeypatch)

    def empty(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"text": ""})

    mock_asr(monkeypatch, empty)
    response = post_audio(client, auth, make_wav(500))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "ASR_EMPTY_TRANSCRIPT"

    calls = []

    def down(_request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(502, json={"error": "down"})

    mock_asr(monkeypatch, down)
    response = post_audio(client, auth, make_wav(500))
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "ASR_FAILED"
    assert response.json()["error"]["message"] == "没听清，请再说一次"
    assert len(calls) == 2
