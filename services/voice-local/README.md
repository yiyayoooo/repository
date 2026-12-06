# 本地语音服务

开发用的 OpenAI 兼容语音服务：faster-whisper 做 ASR，edge-tts 做 TTS。

```bash
pip install -r services/voice-local/requirements.txt
./scripts/voice-local.sh          # 127.0.0.1:12002
```

首次转写会下载 Whisper 模型（默认 `tiny.en`，约 75 MB）。edge-tts 需要访问微软在线语音服务。

把 API 指向它：

```bash
export VOICE_ASR_URL=http://127.0.0.1:12002/v1/audio/transcriptions
export VOICE_ASR_KEY=local
export VOICE_ASR_MODEL=whisper-tiny.en
export VOICE_TTS_URL=http://127.0.0.1:12002/v1/audio/speech
export VOICE_TTS_KEY=local
export VOICE_TTS_MODEL=edge-tts
export VOICE_TTS_VOICE=alloy
```

冒烟测试：

```bash
curl -s -X POST http://127.0.0.1:12002/v1/audio/speech \
  -H 'Content-Type: application/json' \
  -d '{"input":"I led the launch review.","voice":"alloy"}' \
  -o /tmp/tts.mp3

curl -s -X POST http://127.0.0.1:12002/v1/audio/transcriptions \
  -F file=@/tmp/tts.mp3 -F model=whisper-1 -F language=en
```

生产环境替换成自建 SenseVoice / CosyVoice2，接口保持不变。
