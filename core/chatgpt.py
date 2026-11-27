"""ChatGPT 官方数据导出：conversations*.json（会话为 mapping 树）。"""
from __future__ import annotations

import json

from .model import SOURCE_CHATGPT, Conversation, Message

ROLES = ("user", "assistant")


def _text_of(message: dict) -> str:
    parts = (message.get("content") or {}).get("parts") or []
    return "\n".join(p for p in parts if isinstance(p, str)).strip()


def parse_document(data, label: str, warnings: list[str]) -> list[Conversation]:
    """一个 conversations*.json 是会话数组。"""
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return []
    conversations = []
    for raw in data:
        if not isinstance(raw, dict):
            continue
        conversation = _parse_conversation(raw, label, warnings)
        if conversation:
            conversations.append(conversation)
    return conversations


def _parse_conversation(raw: dict, label: str, warnings: list[str]) -> Conversation | None:
    messages = []
    for node in (raw.get("mapping") or {}).values():
        if not isinstance(node, dict):
            continue
        message = node.get("message")
        if not isinstance(message, dict):
            continue
        role = (message.get("author") or {}).get("role")
        if role not in ROLES:
            continue
        text = _text_of(message)
        if not text:
            continue
        messages.append(Message(time=message.get("create_time") or 0, role=role, text=text))
    messages.sort(key=lambda m: m.time)
    created = raw.get("create_time") or (messages[0].time if messages else 0)
    return Conversation(
        source=SOURCE_CHATGPT,
        id=raw.get("id") or "",
        title=raw.get("title") or "Untitled",
        created=created,
        updated=raw.get("update_time") or (messages[-1].time if messages else 0),
        messages=messages,
    )


def looks_like(data) -> bool:
    """判断一个已解析的 JSON 是不是 ChatGPT 会话数组。"""
    items = data if isinstance(data, list) else [data]
    for item in items:
        if isinstance(item, dict) and "mapping" in item:
            return True
    return False


def load_text(raw: bytes, label: str, warnings: list[str]) -> list[Conversation]:
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as ex:
        warnings.append(f"{label}：不是有效的 UTF-8 JSON（{ex}）")
        return []
    return parse_document(data, label, warnings)
