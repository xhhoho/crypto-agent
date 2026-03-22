# Design: KuCoin Trading Agent v8 — Persistence + Memory

**Date:** 2026-03-23
**Status:** IMPLEMENTED

---

## Goal

Agent 有记忆，数据有落盘，跨会话连续，可复盘。

---

## Design Principle

单用户本地工具 → 文件化实现，借鉴 Claude Code 的做法：
- 对话历史 → JSONL（每行一条消息，每天一个文件）
- 交易记录 → JSONL（append-only）
- Agent 记忆 → YAML（key-value，人可读可编辑）
- **零额外依赖**：stdlib `json` + `pathlib`，YAML 用已有的 pyyaml

---

## Directory Layout

```
data/                          ← gitignored（个人数据不上传）
├── conversations/
│   └── 2026-03-23.jsonl      ← 当日所有对话，每行一条消息
├── trades.jsonl               ← 所有成交记录，append-only
├── balance_snapshots.jsonl    ← 余额快照
└── memory.yaml                ← agent 偏好和记忆
```

---

## Auto-logging

- 每条用户消息 → 自动写入 conversations/
- 每条 assistant 回复 → 自动写入 conversations/
- 每次成功下单 → 自动写入 trades.jsonl

---

## New Agent Tools

`get_trade_summary`, `get_recent_conversation`, `get_memory`, `set_memory`

---

## Example

```
你: 帮我记住我常用 BTC/USDT 和 ETH/USDT
Agent: [调用 set_memory] 已记住: preferred_symbols = ['BTC/USDT', 'ETH/USDT']

你: 我这周交易了几笔？
Agent: [调用 get_trade_summary] 最近7天 5 笔，买 3 卖 2，涉及 BTC/USDT
```
