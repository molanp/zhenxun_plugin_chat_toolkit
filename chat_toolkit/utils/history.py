"""获取对话上下文，窗口起点按步长移动以便命中提示词缓存。"""

from typing import Any

from nonebot.adapters import Bot, Event
from nonebot.adapters.onebot.v11 import Bot as V11Bot
from nonebot_plugin_alconna import At, UniMessage
from nonebot_plugin_alconna.uniseg import get_message_id
from nonebot_plugin_uninfo import Uninfo

from zhenxun.services.log import logger

from . import get_username
from .xmlify import (
    _as_dict,
    _message_seq,
    _sender_id,
    _to_uni_message,
    normalize_history_messages,
)

_ANCHORS: dict[tuple[str, str, str], str] = {}
"""每个会话的窗口起点（最早一条消息的 seq），只在需要时才后移"""


def current_message_id(bot: Bot, event: Event) -> str:
    try:
        return str(get_message_id(event, bot))
    except Exception:
        return str(getattr(event, "message_id", "") or "")


def _current_message_dict(
    event: Event, session: Uninfo, message: UniMessage, message_id: str
) -> dict[str, Any]:
    """把触发消息转换成 xmlify 能识别的历史消息格式"""
    return {
        "message_id": message_id,
        "message_type": "group" if session.scene.is_group else "private",
        "group_id": session.scene.id if session.scene.is_group else None,
        "user_id": session.user.id,
        "time": getattr(event, "time", None),
        "sender": {
            "user_id": session.user.id,
            "nickname": session.user.name or session.user.nick or "",
            "card": (session.member.nick if session.member else None)
            or get_username(session),
        },
        "message": message,
    }


async def _fetch_history(bot: Bot, session: Uninfo, count: int) -> list[dict[str, Any]]:
    """获取最近的历史消息；目前只有 OneBot v11 提供历史消息接口"""
    if not isinstance(bot, V11Bot):
        return []
    try:
        if session.scene.is_group:
            raw = await bot.get_group_msg_history(
                group_id=int(session.scene.id), count=count
            )
        else:
            raw = await bot.get_friend_msg_history(
                user_id=int(session.user.id), count=count
            )
    except Exception as e:
        logger.warning(f"获取历史消息失败，只使用当前消息: {e}", "chat_toolkit")
        return []
    return normalize_history_messages(raw)


async def fetch_anchored_history(
    bot: Bot,
    event: Event,
    session: Uninfo,
    message: UniMessage,
    context_window: int,
    context_step: int,
) -> tuple[list[dict[str, Any]], str]:
    """获取以当前消息结尾的上下文

    窗口起点每隔 context_step 条消息才后移一次，期间连续的请求共享同一条最早的消息，
    上下文只在末尾追加，序列化后的前缀保持不变，便于命中模型提供商的提示词缓存。
    实际提供的消息数在 context_window 到 context_window + context_step - 1 之间浮动。

    返回:
        tuple: (上下文消息列表, 触发消息的 seq)
    """
    context_window = max(1, context_window)
    context_step = max(1, context_step)
    max_size = context_window + context_step - 1
    messages = await _fetch_history(bot, session, max_size + 1)

    # 历史接口不可用或还没收录触发消息时，手动补上
    message_id = current_message_id(bot, event)
    if not message_id or all(_message_seq(m) != message_id for m in messages):
        messages.append(_current_message_dict(event, session, message, message_id))

    key = (session.self_id, session.scene.type.name, session.scene.id)
    seqs = [_message_seq(m) for m in messages]
    anchor = _ANCHORS.get(key)
    if anchor in seqs:
        start = seqs.index(anchor)
        if len(messages) - start <= max_size:
            return messages[start:], message_id
    start = max(0, len(messages) - context_window)
    _ANCHORS[key] = seqs[start]
    return messages[start:], message_id


def collect_mentionable(messages: list[dict[str, Any]], bot: Bot) -> dict[str, str]:
    """上下文中出现过的人（发过消息或被 @ 过），只有他们可以被 @"""
    mentionable: dict[str, str] = {}
    for message in messages:
        sender = _as_dict(message.get("sender"))
        if sender_id := _sender_id(message):
            mentionable[sender_id] = str(
                sender.get("card") or sender.get("nickname") or ""
            )
        try:
            uni = _to_uni_message(message.get("message"), bot)
        except Exception:
            continue
        for segment in uni:
            if isinstance(segment, At) and segment.flag == "user":
                mentionable.setdefault(segment.target, "")
    return mentionable
