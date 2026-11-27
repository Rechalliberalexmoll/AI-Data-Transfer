"""DeepSeek 官方数据导出：一个会话一个 <uuid>.json，消息为 parent_id 树。

只导出「当前生效的那条分支」（从 current_message_id 逐级回溯 parent_id），
被重新生成/改写而放弃的分支不进 Markdown，只在日志里报数量。
"""
from __future__ import annotations

import json
from datetime import datetime

from .model import SOURCE_DEEPSEEK, Conversation, Message

ROLE_MAP = {"USER": "user", "ASSISTANT": "assistant"}
MAX_REF_SNIPPET = 0


def iso_to_epoch(value) -> float:
    if not value or not isinstance(value, str):
        return 0.0
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def _active_chain(conversation: dict) -> tuple[list[dict], int]:
    """返回 (当前分支上的消息, 被放弃的消息数)。"""
    messages = [m for m in (conversation.get("messages") or []) if isinstance(m, dict)]
    by_id = {m.get("id"): m for m in messages}
    current = conversation.get("current_message_id")
    chain = []
    node = by_id.get(current)
    seen = set()
    while isinstance(node, dict) and node.get("id") not in seen:
        seen.add(node.get("id"))
        chain.append(node)
        parent_id = node.get("parent_id")
        node = by_id.get(parent_id) if parent_id is not None else None
    if not chain:
        chain = sorted(messages, key=lambda m: (iso_to_epoch(m.get("inserted_at")), m.get("id") or 0))
    chain.reverse()
    return chain, max(0, len(messages) - len(chain))


def _refs_from_results(results) -> list[dict]:
    refs = []
    for item in results or []:
        if not isinstance(item, dict):
            continue
        url = item.get("url") or ""
        if not url:
            continue
        refs.append(
            {
                "title": item.get("title") or url,
                "url": url,
                "site": item.get("site_name") or "",
            }
        )
    return refs


def _parse_message(raw: dict) -> Message:
    message = Message(time=iso_to_epoch(raw.get("inserted_at")), role=ROLE_MAP.get(raw.get("role"), "assistant"))
    thinking_parts, text_parts, queries = [], [], []
    for fragment in raw.get("fragments") or []:
        if not isinstance(fragment, dict):
            continue
        kind = fragment.get("type")
        if kind == "REQUEST":
            role_text = fragment.get("content") or ""
            if role_text:
                message.role = "user"
                text_parts.append(role_text)
        elif kind == "RESPONSE":
            if fragment.get("content"):
                message.role = "assistant"
                text_parts.append(fragment["content"])
        elif kind == "THINK":
            if fragment.get("content"):
                thinking_parts.append(fragment["content"])
            try:
                message.thinking_secs += float(fragment.get("elapsed_secs") or 0)
            except (TypeError, ValueError):
                pass
        elif kind == "TEMPLATE_RESPONSE":
            message.note = (fragment.get("content") or "").strip()
        elif kind == "FILE":
            for item in fragment.get("files") or []:
                if isinstance(item, dict) and item.get("file_name"):
                    message.files.append(item["file_name"])
        elif kind in ("TOOL_SEARCH", "TOOL_OPEN", "TOOL_IMAGE_SEARCH"):
            for query in fragment.get("queries") or []:
                if isinstance(query, str) and query.strip():
                    queries.append(query.strip())
            if kind == "TOOL_OPEN" and fragment.get("url"):
                message.refs.append(
                    {
                        "title": fragment.get("title") or fragment["url"],
                        "url": fragment["url"],
                        "site": fragment.get("site_name") or "",
                    }
                )
            else:
                message.refs.extend(_refs_from_results(fragment.get("results")))
        # CONTENT_RISK 是平台水印（"AI-generated, for reference only"），跳过
    seen = set()
    message.refs = [r for r in message.refs if not (r["url"] in seen or seen.add(r["url"]))]
    message.text = "\n\n".join(p.strip() for p in text_parts if p.strip())
    message.thinking = "\n\n".join(p.strip() for p in thinking_parts if p.strip())
    message.queries = list(dict.fromkeys(queries))
    return message


def parse_document(data, label: str, warnings: list[str]) -> list[Conversation]:
    """一个 <uuid>.json 就是一个会话对象。"""
    if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
        return []
    chain, dropped = _active_chain(data)
    title = data.get("title") or "Untitled"
    messages = [m for m in (_parse_message(raw) for raw in chain) if not m.empty]
    if dropped:
        warnings.append(f"「{title}」有 {dropped} 条已放弃的分支消息未导出")
    return [
        Conversation(
            source=SOURCE_DEEPSEEK,
            id=data.get("id") or "",
            title=title,
            created=iso_to_epoch(data.get("inserted_at")) or (messages[0].time if messages else 0),
            updated=iso_to_epoch(data.get("updated_at")) or (messages[-1].time if messages else 0),
            messages=messages,
        )
    ]


def looks_like(data) -> bool:
    return isinstance(data, dict) and isinstance(data.get("messages"), list)


def load_text(raw: bytes, label: str, warnings: list[str]) -> list[Conversation]:
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as ex:
        warnings.append(f"{label}：不是有效的 UTF-8 JSON（{ex}）")
        return []
    return parse_document(data, label, warnings)
