"""两种导出格式归一化后的内部模型。"""
from __future__ import annotations

from dataclasses import dataclass, field

SOURCE_CHATGPT = "chatgpt"
SOURCE_DEEPSEEK = "deepseek"

SOURCE_LABELS = {SOURCE_CHATGPT: "ChatGPT", SOURCE_DEEPSEEK: "DeepSeek"}


@dataclass
class Message:
    time: float                     # epoch 秒；0 表示未知
    role: str                       # "user" | "assistant"
    text: str = ""
    thinking: str = ""              # DeepSeek 的思考过程
    thinking_secs: float = 0.0
    refs: list[dict] = field(default_factory=list)   # {"title","url","site"}
    queries: list[str] = field(default_factory=list)  # 联网检索用的检索词
    files: list[str] = field(default_factory=list)   # 附件文件名
    note: str = ""                  # 占位提示 / 异常说明

    @property
    def empty(self) -> bool:
        return not (self.text or self.thinking or self.refs or self.files or self.note)


@dataclass
class Conversation:
    source: str
    id: str
    title: str
    created: float
    updated: float
    messages: list[Message] = field(default_factory=list)

    @property
    def source_label(self) -> str:
        return SOURCE_LABELS.get(self.source, self.source)
