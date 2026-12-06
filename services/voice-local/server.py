"""Local OpenAI-compatible voice service for development.

ASR runs faster-whisper on CPU; TTS uses edge-tts (Microsoft online voices).
Not a production deployment: models load in-process and TTS needs network.
"""

import asyncio
import io
import os
import threading

import av
import edge_tts
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from faster_whisper import WhisperModel
from pydantic import BaseModel

ASR_MODEL_NAME = os.environ.get("VOICE_LOCAL_ASR_MODEL", "tiny.en")
DEVICE = os.environ.get("VOICE_LOCAL_DEVICE", "cpu")
COMPUTE_TYPE = os.environ.get("VOICE_LOCAL_COMPUTE", "int8")
MAX_AUDIO_BYTES = 10 * 1024 * 1024
MAX_TEXT_CHARS = 1000

VOICE_MAP = {
    "alloy": "en-US-AriaNeural",
    "echo": "en-US-GuyNeural",
    "fable": "en-GB-RyanNeural",
    "onyx": "en-US-ChristopherNeural",
    "nova": "en-US-JennyNeural",
    "shimmer": "en-US-MichelleNeural",
}

app = FastAPI(title="yiyayo-voice-local")
_model: WhisperModel | None = None
_model_lock = threading.Lock()


def get_model() -> WhisperModel:
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                _model = WhisperModel(ASR_MODEL_NAME, device=DEVICE, compute_type=COMPUTE_TYPE)
    return _model


def decode_audio(data: bytes) -> np.ndarray:
    container = av.open(io.BytesIO(data))
    try:
        if not container.streams.audio:
            raise ValueError("no audio stream")
        stream = container.streams.audio[0]
        resampler = av.AudioResampler(format="fltp", layout="mono", rate=16000)
        chunks: list[np.ndarray] = []
        for frame in container.decode(stream):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray().reshape(-1))
        if not chunks:
            raise ValueError("no audio frames")
        return np.concatenate(chunks).astype(np.float32)
    finally:
        container.close()


async def synthesize(text: str, voice: str) -> bytes:
    communicate = edge_tts.Communicate(text, voice)
    audio = bytearray()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
    return bytes(audio)


@app.get("/health")
def health() -> dict:
    return {"ok": True, "asr": ASR_MODEL_NAME, "tts": "edge-tts"}


@app.post("/v1/audio/transcriptions")
def transcriptions(
    file: UploadFile = File(...),
    model: str = Form("whisper-1"),
    language: str | None = Form(None),
) -> dict:
    data = file.file.read(MAX_AUDIO_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail="empty audio")
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="audio too large")
    try:
        audio = decode_audio(data)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"cannot decode audio: {exc}") from exc
    segments, info = get_model().transcribe(
        audio, language=language or None, vad_filter=True, beam_size=1
    )
    text = " ".join(segment.text.strip() for segment in segments).strip()
    return {"text": text, "language": info.language, "duration": info.duration}


class SpeechIn(BaseModel):
    model: str = "tts-1"
    input: str
    voice: str = "alloy"
    response_format: str = "mp3"


@app.post("/v1/audio/speech")
def speech(body: SpeechIn) -> Response:
    text = body.input.strip()
    if not text:
        raise HTTPException(status_code=400, detail="text required")
    if len(text) > MAX_TEXT_CHARS:
        raise HTTPException(status_code=400, detail="text too long")
    voice = VOICE_MAP.get(body.voice, body.voice)
    try:
        audio = asyncio.run(synthesize(text, voice))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"tts failed: {exc}") from exc
    if not audio:
        raise HTTPException(status_code=502, detail="tts returned no audio")
    return Response(content=audio, media_type="audio/mpeg")
