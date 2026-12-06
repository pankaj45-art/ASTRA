"""Astra Agent — voice engine: speech-to-text + text-to-speech.

Fully local & free (zero API cost):
  STT: faster-whisper (tiny.en/base.en/small.en)  — 75–500 MB, CPU or GPU
  TTS: piper-tts neural voices (~60 MB) with automatic fallbacks:
       piper (best local) -> edge-tts (free online) -> pyttsx3 (Windows system voices)

Everything lazy-loads and degrades gracefully: if a package is missing,
the rest of the agent keeps working and /api/voice/status reports it.
"""
import os

import asyncio
import hashlib
import io
import logging
import threading
import time
from pathlib import Path

from . import config as cfg_mod

log = logging.getLogger("astra.voice")

# ---------------------------------------------------------------- STT ----
_stt_lock = threading.Lock()
_stt_model = None          # loaded WhisperModel
_stt_loaded = False
_stt_error: str | None = None

# ---------------------------------------------------------------- TTS ----
_tts_lock = threading.Lock()
_tts_piper_voice = None    # loaded PiperVoice
_tts_engine_name: str | None = None


def _pkg_available(name: str) -> bool:
    try:
        __import__(name)
        return True
    except Exception:
        return False


def voice_status(cfg: dict) -> dict:
    v = cfg.get("voice", {})
    return {
        "enabled": v.get("enabled", True),
        "stt": {
            "engine": "faster-whisper",
            "model": v.get("stt_model", "base.en"),
            "available": _pkg_available("faster_whisper"),
            "loaded": _stt_loaded,
            "error": _stt_error,
        },
        "tts": {
            "preferred": v.get("tts_engine", "auto"),
            "piper": _pkg_available("piper"),
            "edge": _pkg_available("edge_tts"),
            "system": _pkg_available("pyttsx3"),
            "loaded": _tts_engine_name,
        },
        "cache_dir": str(cache_dir(cfg)),
    }


def cache_dir(cfg: dict) -> Path:
    return cfg_mod.resolve_path(cfg, "voice_cache_dir")


# ------------------------------------------------------------------ STT --
def _load_stt(model_name: str):
    global _stt_model, _stt_loaded, _stt_error
    with _stt_lock:
        if _stt_loaded and _stt_model is not None:
            return _stt_model
        try:
            from faster_whisper import WhisperModel
            try:  # prefer the GPU (your RTX)
                _stt_model = WhisperModel(model_name, device="cuda", compute_type="float16")
            except Exception:
                _stt_model = WhisperModel(model_name, device="cpu", compute_type="int8")
            _stt_loaded = True
            _stt_error = None
            log.info("STT model '%s' loaded", model_name)
        except Exception as e:
            _stt_error = f"Speech-to-text unavailable: {type(e).__name__}: {e}"
            _stt_model = None
        return _stt_model


async def transcribe_cloud(audio_bytes: bytes, cfg: dict) -> tuple:
    """Speech-to-text via the cloud API (Groq's free Whisper endpoint).
    Works on any machine with a key — including free Hugging Face Spaces,
    where local faster-whisper can't run. (v4.3.0)"""
    cloud = cfg.get("cloud") or {}
    if not cloud.get("enabled"):
        return None, "cloud is disabled in config.json"
    key = os.environ.get(cloud.get("api_key_env", ""), "").strip()
    if not key:
        return None, f"no {cloud.get('api_key_env', 'API key')} set"
    base = str(cloud.get("base_url", "https://api.groq.com/openai/v1")).rstrip("/")
    url = base + "/audio/transcriptions"
    try:
        import httpx
        async with httpx.AsyncClient(timeout=180) as c:
            r = await c.post(
                url,
                headers={"Authorization": f"Bearer {key}"},
                data={"model": "whisper-large-v3"},
                files={"file": ("audio.webm", audio_bytes, "audio/webm")})
            if r.status_code != 200:
                return None, f"cloud speech-to-text answered {r.status_code}: {r.text[:120]}"
            text = (r.json().get("text") or "").strip()
        if not text:
            return None, "I couldn't hear any speech — please try again."
        return text, None
    except Exception as e:  # noqa: BLE001
        return None, f"cloud transcription failed ({type(e).__name__}: {e})"


async def transcribe(audio_bytes: bytes, cfg: dict) -> tuple:
    """Turn recorded audio into text. Returns (text | None, error | None).

    Tries local faster-whisper first (private, free), then the cloud
    Whisper endpoint (works on the Space), then a clear error."""
    v = cfg.get("voice", {})
    model_name = v.get("stt_model", "base.en")

    if not _pkg_available("faster_whisper"):
        text, err = await transcribe_cloud(audio_bytes, cfg)
        if text:
            return text, None
        return None, (err or "Speech-to-text is not installed. "
                      "Run setup.bat again or: pip install faster-whisper")

    def _work():
        model = _load_stt(model_name)
        if model is None:
            return None, _stt_error
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as f:
            f.write(audio_bytes)
            tmp = f.name
        try:
            segments, _info = model.transcribe(tmp, vad_filter=True, beam_size=1)
            text = " ".join(s.text for s in segments).strip()
        finally:
            Path(tmp).unlink(missing_ok=True)
        return text, None

    try:
        text, err = await asyncio.to_thread(_work)
    except Exception as e:
        return None, f"Transcription failed: {type(e).__name__}: {e}"
    if not text:
        return None, err or "I couldn't hear any speech — please try again."
    return text, None


# ------------------------------------------------------------------ TTS --
_piper_new_api: bool | None = None   # piper-tts >= 1.7 changed its API


def _piper_voices_dir(cfg: dict) -> Path:
    return cfg_mod.resolve_path(cfg, "voice_cache_dir") / "piper_voices"


def _piper_detect_api() -> str:
    """'new' (piper-tts >= 1.7, ONNX models) or 'old' (classic rhasspy API)."""
    try:
        from piper.download_voices import download_voice  # noqa: F401
        return "new"
    except ImportError:
        return "old"


def _load_piper(cfg: dict):
    """Load the configured piper voice (downloads it on first use, ~60 MB)."""
    global _tts_piper_voice, _tts_engine_name, _piper_new_api
    voice_name = cfg.get("voice", {}).get("piper_voice", "en_US-lessac-medium")
    api = _piper_detect_api()

    if api == "new":
        from piper import PiperVoice
        from piper.download_voices import download_voice
        vdir = _piper_voices_dir(cfg)
        vdir.mkdir(parents=True, exist_ok=True)
        onnx = vdir / f"{voice_name}.onnx"
        if not onnx.exists():
            download_voice(voice_name, vdir)
        _tts_piper_voice = PiperVoice.load(onnx)
    else:
        from piper import PiperVoice, download_voices, get_voice_path
        try:
            download_voices(voice_name)
        except Exception as e:
            log.warning("piper voice download failed (may already exist): %s", e)
        _tts_piper_voice = PiperVoice.load(get_voice_path(voice_name))

    _piper_new_api = (api == "new")
    _tts_engine_name = f"piper ({voice_name})"
    return _tts_piper_voice


def _piper_synth(voice_obj, text: str, new_api: bool) -> bytes:
    """Synthesize with piper and return a complete WAV file as bytes."""
    if new_api:
        import wave
        chunks = list(voice_obj.synthesize(text))
        if not chunks:
            raise ValueError("piper produced no audio")
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(chunks[0].sample_channels or 1)
            w.setsampwidth(chunks[0].sample_width or 2)
            w.setframerate(chunks[0].sample_rate or 22050)
            for c in chunks:
                if hasattr(c, "audio_int16_bytes"):
                    w.writeframes(c.audio_int16_bytes)
                elif hasattr(c, "audio_int16_array"):
                    w.writeframes(c.audio_int16_array.tobytes())
                else:
                    import numpy as np
                    w.writeframes((np.clip(c.audio_float_array, -1, 1) * 32767)
                                  .astype(np.int16).tobytes())
        return buf.getvalue()
    # old API returns a complete wav directly
    return voice_obj.synthesize(text)


async def _edge_synth(text: str, voice: str) -> bytes:
    import edge_tts
    communicate = edge_tts.Communicate(text, voice)
    buf = io.BytesIO()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            buf.write(chunk["data"])
    return buf.getvalue()


def _system_synth(text: str) -> bytes:
    """Windows/macOS built-in voices via pyttsx3 (no downloads at all)."""
    import tempfile
    import pyttsx3
    eng = pyttsx3.init()
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        out = f.name
    try:
        eng.save_to_file(text, out)
        eng.runAndWait()
        return Path(out).read_bytes()
    finally:
        Path(out).unlink(missing_ok=True)


async def synthesize(text: str, cfg: dict) -> dict:
    """Turn text into speech. Returns {"url", "engine"} or {"error"}."""
    global _tts_piper_voice
    v = cfg.get("voice", {})
    preferred = v.get("tts_engine", "auto")
    audio: bytes | None = None
    engine = "unknown"
    ext = "wav"
    errors: list[str] = []

    # 1) piper — best local quality
    if preferred in ("auto", "piper") and _pkg_available("piper"):
        try:
            with _tts_lock:
                if _tts_piper_voice is None:
                    _load_piper(cfg)
                voice_obj = _tts_piper_voice
                new_api = bool(_piper_new_api)
            audio = await asyncio.to_thread(_piper_synth, voice_obj, text, new_api)
            engine = _tts_engine_name or "piper"
        except Exception as e:
            errors.append(f"piper: {e}")
            with _tts_lock:
                _tts_piper_voice = None

    # 2) edge-tts — free online, natural voices
    if audio is None and preferred in ("auto", "edge") and _pkg_available("edge_tts"):
        try:
            audio = await _edge_synth(text, v.get("edge_voice", "en-IN-NeerjaNeural"))
            engine = "edge-tts"
            ext = "mp3"
        except Exception as e:
            errors.append(f"edge-tts: {e}")

    # 3) system voices — always available on Windows
    if audio is None and preferred in ("auto", "system") and _pkg_available("pyttsx3"):
        try:
            audio = await asyncio.to_thread(_system_synth, text)
            engine = "system voices"
        except Exception as e:
            errors.append(f"system: {e}")

    if audio is None:
        msg = ("No text-to-speech engine available. "
               "Run setup.bat again or: pip install piper-tts edge-tts pyttsx3")
        if errors:
            msg += " — " + " | ".join(errors)[:200]
        return {"error": msg}

    key = hashlib.md5(f"{engine}:{text}".encode()).hexdigest()
    cdir = cache_dir(cfg)
    cdir.mkdir(parents=True, exist_ok=True)
    fname = f"{key}.{ext}"
    (cdir / fname).write_bytes(audio)
    _prune_cache(cdir)
    return {"url": f"/api/voice/audio/{fname}", "engine": engine}


def _prune_cache(cdir: Path, max_mb: int = 300) -> None:
    """Keep the TTS cache small — delete oldest files when over budget."""
    try:
        files = sorted(cdir.iterdir(), key=lambda p: p.stat().st_mtime)
        total = sum(p.stat().st_size for p in files)
        for p in files:
            if total <= max_mb * 1024 * 1024:
                break
            total -= p.stat().st_size
            p.unlink(missing_ok=True)
    except OSError:
        pass
