from collections.abc import Awaitable, Callable
import os
from pathlib import Path
import random

from nonebot_plugin_uninfo import Uninfo

from zhenxun.configs.config import BotConfig
from zhenxun.configs.path_config import IMAGE_PATH
from zhenxun.models.ban_console import BanConsole
from zhenxun.services.ai import Agent, RunContext
from zhenxun.services.ai.core.options import GenerationConfig
from zhenxun.services.ai.tools.providers.builtin.web import WebTools
from zhenxun.services.log import logger

from .config import ChatConfig
from .memory import MemoryStore, make_scope
from .tools import REACT_STATE_KEY, SESSION_STATE_KEY, ToolsManager
from .utils import (
    build_prompt,
    build_system_prompt,
    is_harmful_output,
)


def hello() -> tuple[str, Path]:
    """一些打招呼的内容"""
    result = random.choice(
        [
            "哦豁？！",
            "你好！Ov<",
            f"库库库，呼唤{BotConfig.self_nickname}做什么呢",
            "我在呢！",
            "呼呼，叫俺干嘛",
        ]
    )
    img = random.choice(os.listdir(IMAGE_PATH / "zai"))
    return result, IMAGE_PATH / "zai" / img


class ChatManager:
    @staticmethod
    async def _build_agent() -> Agent:
        max_tool_cycles = max(0, int(ChatConfig.get("MAX_TOOL_CALLS_PER_TURN")))
        config = GenerationConfig()
        config.common.max_tokens = int(ChatConfig.get("MAX_TOKENS"))
        config.common.temperature = float(ChatConfig.get("TEMPERATURE"))
        model = ChatConfig.get("PROVIDER")
        tools: list = []
        if max_tool_cycles:
            tools.extend(ToolsManager.get_agent_tools())
            if ChatConfig.get("WEB_SEARCH_ENABLED"):
                # 按框架 AI.web_search 配置自动选择原生联网或搜索接口
                tools.append(WebTools(model or None))
        return Agent(
            name="chat_toolkit",
            instruction=await build_system_prompt(),
            model=model,
            tools=tools,
            generation_config=config,
            config={
                # One extra cycle lets the model produce text after the last tool round.
                "max_cycles": max_tool_cycles + 1,
                "enable_fallback_summary": True,
                "enable_hitl": False,
            },
        )

    @classmethod
    async def normal_chat_result(
        cls,
        *,
        thread: str,
        session: Uninfo,
        message_seq: str,
        react: Callable[[str], Awaitable[None]] | None = None,
    ) -> str:
        """生成回复，失败时抛出异常

        参数:
            thread: 序列化后的上下文
            session: 会话
            message_seq: 需要回复的消息 seq
            react: 工具开始执行时以工具名调用的回调
        """
        memories = await MemoryStore.recall(make_scope(session))
        agent = await cls._build_agent()
        state: dict = {SESSION_STATE_KEY: session}
        if react:
            state[REACT_STATE_KEY] = react
        result = await agent.run(
            build_prompt(
                thread=thread,
                memories=memories,
                session=session,
                message_seq=message_seq,
            ),
            context=RunContext(state=state),
        )

        output = str(result.output or "")
        if output and await is_harmful_output(output):
            logger.warning(
                f"UID {session.user.id} 用户试图套取人设: 封禁 5 分钟",
                "chat_toolkit",
                session=session,
            )
            await BanConsole.ban(
                session.user.id,
                None,
                9999,
                "试图套取人设",
                300,
            )
            return ChatConfig.get("BLOCK_TIP")
        return output
