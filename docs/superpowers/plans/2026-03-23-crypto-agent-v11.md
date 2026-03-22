# KuCoin Trading Agent v11 Implementation Plan — Voice Interface

> **For agentic workers:** Use superpowers:executing-plans or superpowers:subagent-driven-development to implement this plan task-by-task.

**Goal:** 在现有 Agent 对话层上加 STT + TTS，实现 Push-to-talk 语音对话。

**Architecture:** 麦克风 → `sounddevice` 录音 → OpenAI Whisper STT → `TradingAgent.chat()` → OpenAI TTS（逐句流式）→ 扬声器

**Tech Stack:** Python 3.11+, `openai>=1.0.0`, `sounddevice>=0.4.0`, `scipy>=1.0.0`, macOS `say`（TTS 备选）

**Spec:** `docs/superpowers/specs/2026-03-23-kucoin-trading-agent-v11-design.md`

**关键约束:**
- `agent.py` 不改动，`TradingAgent.chat()` 接口不变
- 语音层只处理输入/输出，核心逻辑复用
- TTS 流式：LLM 回复按句分割，逐句合成播放，降低首字延迟

---

## File Map

| File | Action | Responsibility |
|------|--------|----------------|
| `requirements.txt` | Modify | 新增 `openai`, `sounddevice`, `scipy` |
| `voice.py` | Create | `VoiceInterface` 类（录音、STT、TTS） |
| `main_voice.py` | Create | 语音模式 CLI 入口（Push-to-talk 循环） |

---

## Task 1: 依赖安装

**Files:** `requirements.txt`

- [ ] **Step 1: 在 requirements.txt 末尾新增语音依赖**

```
openai>=1.0.0
sounddevice>=0.4.0
scipy>=1.0.0
```

- [ ] **Step 2: 安装依赖**

```bash
source .venv/bin/activate
pip install "openai>=1.0.0" "sounddevice>=0.4.0" "scipy>=1.0.0"
```

期望输出：`Successfully installed ...`

- [ ] **Step 3: 验证可导入**

```bash
python -c "import openai, sounddevice, scipy; print('voice deps OK')"
```

期望输出：`voice deps OK`

- [ ] **Step 4: Commit**

```bash
git add requirements.txt
git commit -m "feat: add openai/sounddevice/scipy for v11 voice interface"
```

---

## Task 2: 创建 voice.py — VoiceInterface 类

**Files:** `voice.py`

三个职责：录音（`record()`）、STT（`transcribe()`）、TTS（`speak()`）。

TTS 支持两种模式：
- 主：OpenAI TTS API (`tts-1`, voice=`alloy`)，播放 mp3 字节流
- 备：macOS `say` 命令（零依赖，无 OpenAI key 时自动降级）

- [ ] **Step 1: 创建 voice.py**

```python
"""VoiceInterface — STT (Whisper) + TTS (OpenAI / macOS say) for the trading agent.

Usage:
    vi = VoiceInterface()
    audio = vi.record()            # blocks until user presses Enter again
    text = vi.transcribe(audio)    # Whisper API → text
    vi.speak(text)                 # TTS → speaker
"""

from __future__ import annotations

import io
import os
import re
import subprocess
import tempfile
import threading
from typing import Generator

import numpy as np
import scipy.io.wavfile as wavfile
import sounddevice as sd

try:
    from openai import OpenAI
    _OPENAI_AVAILABLE = True
except ImportError:
    _OPENAI_AVAILABLE = False

SAMPLE_RATE = 16_000   # Hz — Whisper expects 16kHz
CHANNELS = 1


class VoiceInterface:
    """Push-to-talk voice layer for TradingAgent.

    STT: OpenAI Whisper API (whisper-1). Falls back to error message if unavailable.
    TTS: OpenAI TTS API (tts-1). Falls back to macOS `say` command.
    """

    def __init__(self, language: str = "zh") -> None:
        self._language = language
        self._openai = OpenAI(api_key=os.environ.get("OPENAI_API_KEY")) if _OPENAI_AVAILABLE else None

    # ── Recording ──────────────────────────────────────────────────────────────

    def record(self) -> bytes:
        """Record audio until user presses Enter. Returns WAV bytes (16kHz mono)."""
        print("[按 Enter 开始录音]", end="", flush=True)
        input()
        print("🎙  录音中… 再按 Enter 停止", flush=True)

        frames: list[np.ndarray] = []
        stop_event = threading.Event()

        def _callback(indata: np.ndarray, frame_count: int, time_info, status) -> None:
            frames.append(indata.copy())

        stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype="int16",
            callback=_callback,
        )
        with stream:
            input()  # Block until Enter
            stop_event.set()

        print("⏹  录音结束", flush=True)

        if not frames:
            return b""

        audio = np.concatenate(frames, axis=0)
        buf = io.BytesIO()
        wavfile.write(buf, SAMPLE_RATE, audio)
        return buf.getvalue()

    # ── STT ───────────────────────────────────────────────────────────────────

    def transcribe(self, wav_bytes: bytes) -> str:
        """Transcribe WAV bytes to text using OpenAI Whisper API."""
        if not wav_bytes:
            return ""
        if self._openai is None:
            return "[错误：openai 未安装，无法使用 STT]"

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(wav_bytes)
            tmp_path = f.name

        try:
            with open(tmp_path, "rb") as audio_file:
                result = self._openai.audio.transcriptions.create(
                    model="whisper-1",
                    file=audio_file,
                    language=self._language,
                )
            return result.text.strip()
        finally:
            os.unlink(tmp_path)

    # ── TTS ───────────────────────────────────────────────────────────────────

    def speak(self, text: str) -> None:
        """Synthesize and play text. Uses OpenAI TTS, falls back to macOS say."""
        if not text.strip():
            return
        if self._openai is not None:
            self._speak_openai(text)
        else:
            self._speak_say(text)

    def speak_streaming(self, sentences: Generator[str, None, None]) -> None:
        """Speak sentences as they arrive — lower latency for streaming LLM output."""
        for sentence in sentences:
            if sentence.strip():
                self.speak(sentence)

    # ── Internal TTS ──────────────────────────────────────────────────────────

    def _speak_openai(self, text: str) -> None:
        import tempfile, subprocess
        response = self._openai.audio.speech.create(
            model="tts-1",
            voice="alloy",
            input=text,
        )
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
            f.write(response.content)
            tmp_path = f.name
        try:
            # afplay is available on macOS; fallback to mpg123/ffplay elsewhere
            for player in ("afplay", "mpg123", "ffplay"):
                result = subprocess.run(
                    [player, tmp_path],
                    capture_output=True,
                )
                if result.returncode == 0:
                    break
        finally:
            os.unlink(tmp_path)

    def _speak_say(self, text: str) -> None:
        """macOS say command — zero-dependency fallback."""
        subprocess.run(["say", text], check=False)


# ── Sentence splitter ─────────────────────────────────────────────────────────

def split_sentences(text: str) -> list[str]:
    """Split text into sentences for sentence-by-sentence TTS."""
    # Split on Chinese/English sentence-ending punctuation
    parts = re.split(r'(?<=[。！？.!?])\s*', text)
    return [p.strip() for p in parts if p.strip()]
```

- [ ] **Step 2: 验证语法**

```bash
python -m py_compile voice.py && echo "OK"
```

期望输出：`OK`

- [ ] **Step 3: 验证可导入**

```bash
python -c "from voice import VoiceInterface, split_sentences; print('VoiceInterface OK')"
```

期望输出：`VoiceInterface OK`

- [ ] **Step 4: 验证 split_sentences**

```bash
python -c "
from voice import split_sentences
sentences = split_sentences('BTC当前84230。买一84228，卖一84232。')
print(sentences)
"
```

期望输出：`['BTC当前84230。', '买一84228，卖一84232。']`

- [ ] **Step 5: Commit**

```bash
git add voice.py
git commit -m "feat: VoiceInterface — push-to-talk recording, Whisper STT, OpenAI/say TTS"
```

---

## Task 3: 创建 main_voice.py — 语音 CLI 入口

**Files:** `main_voice.py`

Push-to-talk 循环：录音 → STT → `TradingAgent.chat()` → TTS。
LLM 回复是完整字符串（非流式），分句后逐句 TTS 以降低感知延迟。

- [ ] **Step 1: 创建 main_voice.py**

```python
"""Voice mode CLI entry point for the KuCoin trading agent.

Run:
    python main_voice.py

Push-to-talk:
    Press Enter → speak → press Enter → Agent replies via TTS
    Type 'exit' at any prompt to quit
"""

from __future__ import annotations

from config import load_config
from agent import TradingAgent
from voice import VoiceInterface, split_sentences

BANNER = """
╔═══════════════════════════════════════╗
║   KuCoin Trading Agent  v11 (语音)    ║
║   按 Enter 开始录音，再按 Enter 发送   ║
║   输入 exit 退出                       ║
╚═══════════════════════════════════════╝
"""


def main() -> None:
    config = load_config()
    agent = TradingAgent(config)
    agent.start_stream()
    vi = VoiceInterface(language="zh")

    print(BANNER)
    mode = "沙盒模式" if getattr(config, "sandbox", False) else "⚠️  真实交易模式"
    print(f"当前模式: {mode}\n")

    try:
        while True:
            # Allow text input as override (e.g. 'exit')
            try:
                wav = vi.record()
            except (EOFError, KeyboardInterrupt):
                print("\n再见！")
                break

            if not wav:
                continue

            text = vi.transcribe(wav)
            if not text:
                print("（未识别到语音，请重试）\n")
                continue

            if text.strip().lower() in {"exit", "quit", "退出", "再见"}:
                print("再见！")
                break

            print(f"\n你: {text}")

            reply = agent.chat(text)
            print(f"\nAgent: {reply}\n")

            # Speak reply sentence by sentence
            for sentence in split_sentences(reply):
                vi.speak(sentence)

    finally:
        agent.stop_stream()


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 验证语法**

```bash
python -m py_compile main_voice.py && echo "OK"
```

期望输出：`OK`

- [ ] **Step 3: 验证可导入**

```bash
python -c "import main_voice; print('main_voice OK')"
```

期望输出：`main_voice OK`

- [ ] **Step 4: Commit**

```bash
git add main_voice.py
git commit -m "feat: v11 voice CLI — push-to-talk loop with Whisper STT + sentence-by-sentence TTS"
```

---

## Task 4: 端到端验证

**Prerequisites:** 麦克风已连接，`OPENAI_API_KEY` 已在 `.env`，sounddevice 设备权限已授予

- [ ] **Step 1: 验证录音设备可用**

```bash
python -c "import sounddevice as sd; print(sd.query_devices())"
```

期望：列出系统音频设备，无 PortAudio 报错

- [ ] **Step 2: 验证 Whisper API（需要 OPENAI_API_KEY）**

```bash
python -c "
import os; os.environ.setdefault('OPENAI_API_KEY', os.getenv('OPENAI_API_KEY', ''))
from voice import VoiceInterface
vi = VoiceInterface()
print('VoiceInterface init OK, openai:', vi._openai is not None)
"
```

期望：`VoiceInterface init OK, openai: True`（若有 key）

- [ ] **Step 3: 验证 macOS say 备选**

```bash
python -c "
from voice import VoiceInterface
vi = VoiceInterface.__new__(VoiceInterface)
vi._openai = None
vi._language = 'zh'
vi.speak('测试语音合成')
print('say fallback OK')
"
```

期望：macOS 朗读"测试语音合成"，输出 `say fallback OK`

- [ ] **Step 4: Commit**

```bash
git commit -m "feat: v11 complete — voice interface with Whisper STT and OpenAI/say TTS"
```

---

## v11 Success Criteria

- [ ] `python -m py_compile voice.py main_voice.py` 通过
- [ ] `split_sentences()` 正确分割中英文句子
- [ ] 录音 → WAV bytes → Whisper API → 中文文字识别正确
- [ ] OpenAI TTS API 合成并播放 mp3
- [ ] macOS `say` 作为零依赖备选，在无 OPENAI_API_KEY 时生效
- [ ] `agent.py` / `TradingAgent` 零改动
- [ ] 语音识别到 "exit" / "退出" 时正常退出循环
