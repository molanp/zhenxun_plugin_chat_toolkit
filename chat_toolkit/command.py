from nonebot.plugin import get_plugin_by_module_name
from nonebot_plugin_alconna import Alconna, Subcommand, UniMessage, on_alconna

from zhenxun.services.ai.config import get_llm_config

from .config import ChatConfig

_command = on_alconna(
    Alconna("chat_toolkit", Subcommand("inspect")), priority=5, block=True
)


def _model_name(name: str | None) -> str:
    # 去掉服务商前缀，模型名本身可能带 /
    name = (name or "").strip()
    return name.split("/", 1)[1] if "/" in name else name


def _plugin_version() -> str:
    plugin = get_plugin_by_module_name(__name__)
    extra = (plugin.metadata.extra if plugin and plugin.metadata else None) or {}
    return str(extra.get("version") or "未知")


@_command.assign("inspect")
async def _():
    chat_model = ChatConfig.get("PROVIDER") or get_llm_config().default_models.chat
    vision_model = ChatConfig.get("VISION_PROVIDER")
    lines = [
        f"版本: {_plugin_version()}",
        f"对话模型: {_model_name(chat_model) or '未配置'}",
    ]
    if vision_model and vision_model != ChatConfig.get("PROVIDER"):
        lines.append(f"视觉模型: {_model_name(vision_model)}")
    web_search = "开启" if ChatConfig.get("WEB_SEARCH_ENABLED") else "关闭"
    lines.append(f"联网搜索: {web_search}")
    await UniMessage("\n".join(lines)).finish(reply_to=True)
