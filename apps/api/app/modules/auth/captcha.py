"""滑块验证码的图像生成与答案判定。

工作方式：
1. 服务端画一张 320×160 的图片，在随机横坐标处画一个“缺口”。
2. 缺口横坐标就是答案 answer_x，只存在数据库里，绝不返回给前端。
3. 前端展示图片，用户拖动拼图块，松手时把拼图块的横坐标 offset_x 发给服务端。
4. 服务端比较 offset_x 与 answer_x，误差在 5 像素内视为通过。

为什么自己画图而不用第三方验证码服务：
- 本项目内测规模小，自建没有额外费用与外部依赖。
- 第三方服务通常按次数收费，且会把用户 IP 等数据发给外部。
- 自建的缺点是要自己处理安全和体验细节，这里用“随机图形 + 一次性凭证”先满足需求。

为什么用 Pillow：
Python 最常用的图像处理库，能直接画线、画圆、生成 PNG。
备选是 OpenCV（偏计算机视觉，太重）或 ImageMagick（要额外安装命令行程序）。
"""

import base64
import io
import random

from PIL import Image, ImageDraw

from app.core.config import get_settings

settings = get_settings()

# 画布尺寸与拼图块尺寸。前端需要知道这些值来摆放图片和滑块。
CAPTCHA_WIDTH = 320
CAPTCHA_HEIGHT = 160
CAPTCHA_PIECE_SIZE = 44
# 缺口在图片里的垂直位置。
_CAPTCHA_PIECE_TOP = 58


def _random_color(low: int, high: int) -> tuple[int, int, int]:
    """生成一个 RGB 随机颜色，每个通道限制在 [low, high] 区间。"""
    return (
        random.randint(low, high),
        random.randint(low, high),
        random.randint(low, high),
    )


def render_captcha_image() -> tuple[bytes, int]:
    """生成验证码图片，返回 (PNG 字节, 缺口横坐标)。

    图片内容：
    - 浅色渐变背景，避免太刺眼。
    - 若干随机半透明圆形与线条，干扰简单的图像识别脚本。
    - 深色圆角方块作为缺口，右侧带一个小圆点，看起来像拼图位置。
    """
    image = Image.new("RGB", (CAPTCHA_WIDTH, CAPTCHA_HEIGHT), (245, 247, 250))
    draw = ImageDraw.Draw(image, "RGBA")

    # 1. 背景渐变：从上到下逐行画线，颜色缓慢变化。
    base_r, base_g, base_b = _random_color(220, 245)
    for y in range(CAPTCHA_HEIGHT):
        ratio = y / CAPTCHA_HEIGHT
        color = (
            int(base_r - 20 * ratio),
            int(base_g - 15 * ratio),
            int(base_b - 10 * ratio),
        )
        draw.line([(0, y), (CAPTCHA_WIDTH, y)], fill=color)

    # 2. 随机装饰图形：椭圆与折线，颜色半透明，模拟真实图片的复杂度。
    for _ in range(12):
        x1 = random.randint(-30, CAPTCHA_WIDTH)
        y1 = random.randint(-20, CAPTCHA_HEIGHT)
        x2 = x1 + random.randint(20, 90)
        y2 = y1 + random.randint(20, 70)
        draw.ellipse(
            [x1, y1, x2, y2],
            fill=(*_random_color(120, 220), random.randint(50, 110)),
        )
    for _ in range(6):
        points = [
            (random.randint(0, CAPTCHA_WIDTH), random.randint(0, CAPTCHA_HEIGHT))
            for _ in range(random.randint(2, 4))
        ]
        draw.line(points, fill=(*_random_color(80, 160), 90), width=2)

    # 3. 缺口。开发环境允许固定答案，方便自动化测试；生产环境随机。
    dev_answer = settings.captcha_dev_answer_x if settings.environment == "development" else None
    if dev_answer is not None:
        answer_x = max(10, min(dev_answer, CAPTCHA_WIDTH - CAPTCHA_PIECE_SIZE - 10))
    else:
        answer_x = random.randint(80, CAPTCHA_WIDTH - CAPTCHA_PIECE_SIZE - 30)

    left = answer_x
    top = _CAPTCHA_PIECE_TOP
    right = left + CAPTCHA_PIECE_SIZE
    bottom = top + CAPTCHA_PIECE_SIZE

    # 先画一圈浅色描边，让缺口在深色背景上更明显。
    draw.rounded_rectangle(
        [left - 2, top - 2, right + 2, bottom + 2],
        radius=8,
        outline=(255, 255, 255, 200),
        width=2,
    )
    draw.rounded_rectangle(
        [left, top, right, bottom],
        radius=6,
        fill=(52, 58, 70, 235),
    )
    # 右侧小圆点，模拟拼图的凸起，让缺口看起来更自然。
    center_y = top + CAPTCHA_PIECE_SIZE // 2
    draw.ellipse(
        [right - 7, center_y - 8, right + 9, center_y + 8],
        fill=(52, 58, 70, 235),
    )

    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue(), answer_x


def render_captcha_data_url() -> tuple[str, int]:
    """生成可直接放进 <img> / Image.memory 的 data URL。

    data URL 的格式是 data:image/png;base64,<内容>，
    前端不需要再发一次请求就能显示图片。
    """
    png_bytes, answer_x = render_captcha_image()
    encoded = base64.b64encode(png_bytes).decode("ascii")
    return f"data:image/png;base64,{encoded}", answer_x


def is_offset_within_tolerance(offset_x: int, answer_x: int) -> bool:
    """判断用户拖动的横坐标是否落在允许误差内。

    单独抽成函数，方便单元测试，不需要数据库和网络。
    """
    return abs(offset_x - answer_x) <= settings.captcha_tolerance_px
