"""把单个会话渲染成 Markdown 文本。"""
from __future__ import annotations

import json
from datetime import datetime

FINGERPRINT_MARK = "<!-- chatgpt-export"
SECTIONS = ("user", "assistant")


def safe_filename(name: str) -> str:
    for ch in r'<>:"/\|?*':
        name = name.replace(ch, "_")
    name = "".join(" " if c in "\r\n\t" else c for c in name).strip(" .")
    return (name or "Untitled")[:100]


def timestamp_to_str(ts) -> str:
    if not ts:
        return "Unknown Time"
    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    except (OSError, OverflowError, ValueError, TypeError):
        return "Unknown Time"


def extract_message_text(message: dict) -> str:
    parts = (message.get("content") or {}).get("parts") or []
    return "\n".join(p for p in parts if isinstance(p, str)).strip()


def conversation_messages(conv: dict) -> list[dict]:
    """按时间排序的 user/assistant 消息（mapping 全遍历，含编辑/重生成的分支）。"""
    messages = []
    for node in (conv.get("mapping") or {}).values():
        if not isinstance(node, dict):
            continue
        message = node.get("message")
        if not isinstance(message, dict):
            continue
        role = (message.get("author") or {}).get("role")
        if role not in SECTIONS:
            continue
        text = extract_message_text(message)
        if not text:
            continue
        messages.append({"time": message.get("create_time") or 0, "role": role, "text": text})
    messages.sort(key=lambda m: m["time"])
    return messages


def fingerprint(conv: dict, message_count: int) -> str:
    payload = {
        "id": conv.get("id") or "",
        "update": conv.get("update_time") or 0,
        "messages": message_count,
    }
    return f"{FINGERPRINT_MARK} {json.dumps(payload, ensure_ascii=False)} -->"


def strip_fingerprint(text: str) -> str:
    """去掉首行指纹，用于和旧版脚本产出的文件比对。"""
    lines = text.splitlines(keepends=True)
    if lines and lines[0].lstrip().startswith(FINGERPRINT_MARK):
        return "".join(lines[1:])
    return text


def render(conv: dict, messages: list[dict] | None = None) -> str:
    messages = conversation_messages(conv) if messages is None else messages
    title = conv.get("title") or "Untitled"
    out = [fingerprint(conv, len(messages)), "", f"# {title}", ""]
    for msg in messages:
        out.append(f"## {timestamp_to_str(msg['time'])}")
        out.append("")
        out.append(f"### {'User' if msg['role'] == 'user' else 'Assistant'}")
        out.append("")
        out.append(msg["text"])
        out.append("")
        out.append("---")
        out.append("")
    return "\n".join(out).rstrip("\n") + "\n"
