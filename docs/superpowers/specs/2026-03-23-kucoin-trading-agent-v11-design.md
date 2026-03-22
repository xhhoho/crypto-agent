# Design: KuCoin Trading Agent v11 — Voice Interface

**Date:** 2026-03-23
**Status:** DRAFT

---

## Goal

在 Agent 对话层上加 STT + TTS，变成可以语音对话的交易助手。

---

## Architecture

```
麦克风输入
  → STT (Whisper API)
    → TradingAgent.chat()
      → TTS (OpenAI TTS)
        → 扬声器输出
```

---

## 关键设计决策

**STT**：OpenAI Whisper API（`whisper-1`）。本地 Whisper 作为备选（无网络依赖，但需要安装 `openai-whisper`）。

**TTS**：OpenAI TTS API（`tts-1`，voice=`alloy`）。macOS 系统 `say` 命令作为零依赖备选。

**交互模式**：Push-to-talk（按 Enter 开始录音，再按 Enter 停止发送）。不做唤醒词（复杂度高，收益低）。

**流式输出**：LLM 流式生成 → 边生成边 TTS → 减少延迟。分句后逐句合成播放。

**录音**：`sounddevice` + `scipy`（WAV 格式），或 `pyaudio`。

---

## 依赖

```
openai>=1.0.0       # Whisper API + TTS API
sounddevice>=0.4.0  # 录音
scipy>=1.0.0        # WAV 写入
```

---

## 新增文件

- `voice.py` — VoiceInterface 类（录音、STT、TTS）
- `main_voice.py` — 语音模式 CLI 入口

## 不改动

- `agent.py` 不变（TradingAgent.chat() 接口不变）
- 语音只是输入/输出层，核心逻辑复用

---

## 示例交互

```
[按 Enter 开始说话]
你: "帮我看看 BTC 现在多少钱"
[按 Enter 停止，发送给 Whisper]
Agent: [TTS 播报] "BTC/USDT 当前 84,230 USDT，买一 84,228，卖一 84,232"
```
