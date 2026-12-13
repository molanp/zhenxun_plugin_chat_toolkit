from typing import ClassVar

from nonebot_plugin_uninfo import Uninfo

from zhenxun.services.ai.core.messages.models import LLMMessage
from zhenxun.services.ai.core.messages.parts import ImagePart, TextPart
from zhenxun.services.ai.llm import chat

from ..config import ChatConfig
from ..utils.image import download_image, resolve_image_url
from .AbstractTool import AbstractTool


class DescribeImageTool(AbstractTool):
    """单独指定了视觉模型时使用：由视觉模型描述图片"""

    name = "describe_image"
    description = "描述图片内容，或对图片内容提出特定的问题。"

    parameters: ClassVar = {
        "type": "object",
        "properties": {
            "image_id": {
                "type": "string",
                "description": "图片的 id，可以是普通图片 id 或 avatar:QQ号 格式",
            },
            "question": {
                "type": "string",
                "description": "对图片提出的问题",
            },
        },
        "required": ["image_id"],
    }

    async def func(
        self, session: Uninfo, image_id: str, question: str | None = None
    ) -> str:
        data = await download_image(resolve_image_url(session, image_id))
        result = await chat(
            message=LLMMessage.user(
                content=[
                    ImagePart(raw=data),
                    TextPart(
                        text=question or "请描述这张图片的内容。"
                    ),
                ],
            ),
            model=ChatConfig.get("VISION_PROVIDER") or ChatConfig.get("PROVIDER"),
        )
        return result.text
