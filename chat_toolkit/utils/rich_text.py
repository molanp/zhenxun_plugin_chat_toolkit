"""把模型回复中的表情和 @ 标记（[face:ID] / [mention:QQ号]）转换成消息段。"""

from collections.abc import Mapping
from dataclasses import dataclass, field
import json
from pathlib import Path
import re

from nonebot_plugin_alconna import At, Emoji, Segment, Text, UniMessage

_FACE_NAMES: dict[int, str] = {
    int(face_id): name
    for face_id, name in json.loads(
        (Path(__file__).parent.parent / "faces.json").read_text(encoding="utf-8")
    ).items()
}

_TAG = re.compile(r"\[(face|mention):([^\]]*)\]")


def face_name(face_id: int) -> str | None:
    return _FACE_NAMES.get(face_id)


@dataclass
class RichTextResult:
    message: UniMessage
    plain: str
    """回复的纯文本形式，表情写作 [名称]，@ 写作 @名称"""
    dropped: list[str] = field(default_factory=list)
    """格式错误或不允许、已被删除的标记"""


def parse_rich_text(
    text: str, *, is_group: bool, mentions: Mapping[str, str]
) -> RichTextResult:
    """把 [face:ID] 和 [mention:QQ号] 标记转换成消息段

    格式错误、表情 ID 不存在、或 @ 了不允许的人的标记会被删除，不会原样发出。

    参数:
        text: 模型的回复
        is_group: 是否为群聊，@ 只在群聊中有效
        mentions: 允许 @ 的 QQ 号与显示名称
    """
    segments: list[Segment] = []
    plain: list[str] = []
    dropped: list[str] = []
    buffer = ""

    def flush() -> None:
        nonlocal buffer
        if buffer:
            segments.append(Text(buffer))
            buffer = ""

    last = 0
    for match in _TAG.finditer(text):
        buffer += text[last : match.start()]
        plain.append(text[last : match.start()])
        last = match.end()

        kind, raw_id = match.group(1), match.group(2).strip()
        if not raw_id.isdigit():
            kind = ""
        if kind == "face" and int(raw_id) in _FACE_NAMES:
            flush()
            segments.append(Emoji(raw_id))
            plain.append(f"[{_FACE_NAMES[int(raw_id)]}]")
        elif kind == "mention" and is_group and raw_id in mentions:
            flush()
            segments.append(At("user", raw_id))
            plain.append(f"@{mentions[raw_id] or raw_id}")
        else:
            dropped.append(match.group(0))
    buffer += text[last:]
    plain.append(text[last:])
    flush()

    # 去掉首尾空白，删除后变空的文本段直接丢弃
    if segments and isinstance(segments[0], Text):
        if stripped := segments[0].text.lstrip():
            segments[0] = Text(stripped)
        else:
            segments.pop(0)
    if segments and isinstance(segments[-1], Text):
        if stripped := segments[-1].text.rstrip():
            segments[-1] = Text(stripped)
        else:
            segments.pop()

    return RichTextResult(UniMessage(segments), "".join(plain).strip(), dropped)
