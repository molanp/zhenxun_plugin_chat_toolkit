"""图片资源：解析图片 id（含 avatar:QQ号）并下载图片。"""

from nonebot_plugin_uninfo import Uninfo

from zhenxun.services.network_proxy import ManagedAsyncClient

from ..config import ThreadCache

MAX_IMAGE_BYTES = 10 * 1024 * 1024


def resolve_image_url(session: Uninfo, image_id: str) -> str:
    """把图片 id 解析为下载地址

    支持上下文中的普通图片 id，以及 avatar:QQ号 格式的头像。
    """
    image_id = image_id.strip()
    if image_id.startswith("avatar"):
        uin = image_id.split(":", 1)[-1].strip()
        if not uin.isdigit():
            raise ValueError(f"头像 id 格式应为 avatar:QQ号，收到 {image_id}")
        return f"https://q1.qlogo.cn/g?b=qq&nk={uin}&s=640"
    image_info = ThreadCache.get_resource(session.user.id, image_id)
    if not image_info or not image_info.get("url"):
        raise ValueError(f"找不到 id 为 '{image_id}' 的图片资源")
    # QQ 图片链接的 https 证书经常有问题，沿用 http 访问
    return image_info["url"].replace("https://", "http://")


async def download_image(url: str) -> bytes:
    async with ManagedAsyncClient(timeout=20, follow_redirects=True) as client:
        response = await client.get(url)
        response.raise_for_status()
        data = response.content
    if not data:
        raise ValueError("图片内容为空")
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError(f"图片超过 {MAX_IMAGE_BYTES // 1024 // 1024} MB 限制")
    return data
