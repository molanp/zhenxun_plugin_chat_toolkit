from nonebot import get_driver, on_message
from nonebot.adapters import Bot, Event
from nonebot.rule import Rule
from nonebot_plugin_alconna import (
    Image,
    Text,
    UniMessage,
    UniMsg,
    message_reaction,
)
from nonebot_plugin_uninfo import Uninfo

from zhenxun.services.log import logger

from .config import ChatConfig, ThreadCache
from .data_source import (
    ChatManager,
    hello,
)
from .tools import ToolsManager
from .utils import clean_reply_xml, send_face
from .utils.history import collect_mentionable, fetch_anchored_history
from .utils.rich_text import parse_rich_text
from .utils.xmlify import ResourceIndex, XmlifyOptions, xmlify_thread_sync

INIT = True

BLOCK_RANGES = [
    (3328144510, 3328144510),
    (66600000, 66600000),
    (2854196301, 2854216399),
    (3889000000, 3889999999),
    (4010000000, 4019999999),
]

FACE_PROCESSING = 424
"""按下按钮：开始处理"""
FACE_BUSY = 373
"""忙：调用其他工具"""
FACE_REJECT = 479
"""不对不对：拒绝回复"""
FACE_ERROR = 41
"""发抖：处理失败"""
TOOL_FACES = {
    "view_image": 289,  # 睁眼
    "describe_image": 289,
    "remember": 481,  # 学习
    "forget": 481,
}


async def block_qbot(session: Uninfo) -> bool:
    """过滤自己和常见 QQ 机器人账号，返回 False 表示应被拦截。"""
    uid = session.user.id
    if uid == session.self_id:
        return False
    if not uid.isdigit():
        return True

    qq = int(uid)
    return not any(start <= qq <= end for start, end in BLOCK_RANGES)


async def should_trigger(event: Event) -> bool:
    """@、回复机器人、私聊，或者消息中包含触发关键词"""
    if event.is_tome():
        return True
    keywords = [kw for kw in ChatConfig.get("TRIGGER_KEYWORDS") or [] if kw]
    if not keywords:
        return False
    try:
        text = event.get_plaintext()
    except Exception:
        return False
    return any(kw in text for kw in keywords)


@get_driver().on_startup
async def init_tools():
    disabled_tools: list[str] = []
    if not ChatConfig.get("MEMORY_ENABLED"):
        disabled_tools.extend(["remember", "forget"])
    vision = ChatConfig.get("VISION_PROVIDER")
    if vision and vision != ChatConfig.get("PROVIDER"):
        disabled_tools.append("view_image")
    else:
        disabled_tools.append("describe_image")
    await ToolsManager.init(disable_tools=disabled_tools)


chat = on_message(
    priority=999,
    block=True,
    rule=Rule(should_trigger) & Rule(block_qbot),
)


@chat.handle()
async def _(bot: Bot, event: Event, msg: UniMsg, session: Uninfo):
    is_group = session.scene.is_group
    reacted: set[int] = set()

    async def react(face_id: int) -> None:
        """给触发消息加表情回应，每种表情只加一次；只在群聊中生效"""
        if not is_group or face_id in reacted:
            return
        reacted.add(face_id)
        try:
            await message_reaction(str(face_id), event=event, bot=bot)
        except Exception as e:
            logger.debug(f"表情回应 {face_id} 失败: {e}", "chat_toolkit.chat")

    async def react_tool(tool_name: str) -> None:
        await react(TOOL_FACES.get(tool_name, FACE_BUSY))

    await react(FACE_PROCESSING)

    plain_text = msg.extract_plain_text().strip()
    if not plain_text:
        text, image_path = hello()
        await UniMessage([Text(text), Image(path=image_path)]).finish(reply_to=True)

    try:
        history, message_seq = await fetch_anchored_history(
            bot,
            event,
            session,
            msg,
            context_window=int(ChatConfig.get("CONTEXT_WINDOW")),
            context_step=int(ChatConfig.get("CONTEXT_STEP") or 1),
        )
        resource_index = ResourceIndex()
        thread = xmlify_thread_sync(
            messages=history,
            bot=bot,
            options=XmlifyOptions(
                max_forward_depth=ChatConfig.get("MAX_FORWARD_DEPTH"),
                resource_index=resource_index,
            ),
        )
        ThreadCache.set(session.user.id, thread, resource_index)

        result = await ChatManager.normal_chat_result(
            thread=thread.xml_content,
            session=session,
            message_seq=message_seq,
            react=react_tool,
        )
    except Exception as e:
        logger.error("对话处理失败", "chat_toolkit.chat", session=session, e=e)
        await react(FACE_ERROR)
        return

    logger.info(
        f"问题: {plain_text} 回答: {result or '（空响应）'}",
        "chat_toolkit.chat",
        session=session,
    )
    if not result:
        return

    if result.lstrip().startswith("no_reply"):
        logger.warning(
            f"Rejected message from {session.user.id} in {session.scene.name}"
            f" {session.scene.id}: {result}",
            "chat_toolkit.chat",
        )
        await react(FACE_REJECT)
        return

    result = clean_reply_xml(result)
    if ChatConfig.get("RICH_TEXT_ENABLED"):
        mentions = collect_mentionable(history, bot)
        mentions.pop(session.self_id, None)
        parsed = parse_rich_text(result, is_group=is_group, mentions=mentions)
        if parsed.dropped:
            logger.warning(
                f"回复中有无效的表情或 @ 标记，已丢弃: {' '.join(parsed.dropped)}",
                "chat_toolkit.chat",
                session=session,
            )
        reply = parsed.message
    else:
        reply = UniMessage(Text(result.strip()))
    if not reply:
        return

    await reply.send(reply_to=True)
    if face := await send_face(bot):
        await face.send()
