from typing import ClassVar

from nonebot_plugin_uninfo import Uninfo

from zhenxun.services.ai.core.messages.parts import ImagePart, TextPart
from zhenxun.services.ai.tools.models import ToolResult

from ..utils.image import download_image, resolve_image_url
from .AbstractTool import AbstractTool


class ViewImageTool(AbstractTool):
    """未单独指定视觉模型时使用：把图片直接交给对话模型查看"""

    name = "view_image"
    description = "查看图片内容"

    parameters: ClassVar = {
        "type": "object",
        "properties": {
            "image_id": {
                "type": "string",
                "description": "图片的 id，可以是普通图片 id 或 avatar:QQ号 格式",
            },
        },
        "required": ["image_id"],
    }

    async def func(self, session: Uninfo, image_id: str) -> ToolResult:
        data = await download_image(resolve_image_url(session, image_id))
        return ToolResult(
            output=[TextPart(text=f"图片 {image_id} 的内容如下："), ImagePart(raw=data)]
        )
