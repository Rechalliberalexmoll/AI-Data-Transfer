"""把归一化后的会话渲染成 Markdown 文本。"""
from __future__ import annotations

import json
from datetime import datetime

from .model import Conversation, Message

# 标记沿用 v0.1/v0.2 的写法，保证旧导出的文件能继续被「覆盖检测」认出来
FINGERPRINT_MARK = "<!-- chatgpt-export"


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


def fingerprint(conversation: Conversation) -> str:
    payload = {
        "id": conversation.id,
        "source": conversation.source,
        "update": conversation.updated,
        "messages": len(conversation.messages),
    }
    return f"{FINGERPRINT_MARK} {json.dumps(payload, ensure_ascii=False)} -->"


def strip_fingerprint(text: str) -> str:
    """去掉首行指纹，用于和旧版本产出的文件比对。"""
    lines = text.splitlines(keepends=True)
    if lines and lines[0].lstrip().startswith(FINGERPRINT_MARK):
        return "".join(lines[1:])
    return text


def _render_details(summary: str, lines: list[str]) -> list[str]:
    return [f"<details><summary>{summary}</summary>", "", *lines, "", "</details>", ""]


def _render_refs(refs: list[dict]) -> list[str]:
    lines = []
    for ref in refs:
        title = (ref.get("title") or ref.get("url") or "").strip()
        site = f" — {ref['site']}" if ref.get("site") else ""
        lines.append(f"- [{title}]({ref['url']}){site}")
    return lines


def render_message(message: Message) -> list[str]:
    out = [f"## {timestamp_to_str(message.time)}", ""]
    out.append("### User" if message.role == "user" else "### Assistant")
    out.append("")
    if message.note:
        out += [f"> {message.note}", ""]
    if message.thinking:
        secs = f"（{message.thinking_secs:.1f} 秒）" if message.thinking_secs else ""
        out += _render_details(f"思考过程{secs}", [message.thinking])
    if message.text:
        out += [message.text, ""]
    if message.files:
        out += ["**附件**", "", *[f"- {name}" for name in message.files], ""]
    if message.refs or message.queries:
        lines = []
        if message.queries:
            lines += ["检索词：" + " / ".join(message.queries), ""]
        lines += _render_refs(message.refs)
        summary = f"参考资料（{len(message.refs)}）"
        if message.queries:
            summary += f" · 检索 {len(message.queries)} 次"
        out += _render_details(summary, lines)
    out += ["---", ""]
    return out


def render(conversation: Conversation) -> str:
    out = [fingerprint(conversation), "", f"# {conversation.title}", ""]
    for message in conversation.messages:
        out += render_message(message)
    return "\n".join(out).rstrip("\n") + "\n"
