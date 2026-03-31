from __future__ import annotations

import hashlib

from PySide6.QtCore import QRect, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImage, QImageReader, QPainter, QPainterPath, QPen, QPixmap, QTextOption

from .models import Member, Message, StyleConfig
from .resources import emo_path, resolve_avatar_path


def render_chat_image(
    width: int,
    height: int,
    members: dict[str, Member],
    messages: list[Message],
    style: StyleConfig,
    opacity: float,
    show_transparent_grid: bool = False,
) -> QImage:
    image = QImage(width, height, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)

    painter = QPainter(image)
    try:
        draw_chat_scene(
            painter,
            QRectF(0, 0, width, height),
            members,
            messages,
            style,
            opacity,
            show_transparent_grid=show_transparent_grid,
        )
    finally:
        painter.end()

    return image


def draw_chat_scene(
    painter: QPainter,
    rect: QRectF,
    members: dict[str, Member],
    messages: list[Message],
    style: StyleConfig,
    opacity: float,
    show_transparent_grid: bool = False,
) -> None:
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)

    _draw_background(painter, rect, style, show_transparent_grid)
    if opacity <= 0.01:
        return

    painter.save()
    try:
        painter.setOpacity(opacity)
        _draw_messages(painter, rect, members, messages, style)
    finally:
        painter.restore()


def _draw_background(
    painter: QPainter,
    rect: QRect | QRectF,
    style: StyleConfig,
    show_transparent_grid: bool,
) -> None:
    int_rect = rect if isinstance(rect, QRect) else rect.toRect()
    if style.background_mode == "white":
        painter.fillRect(int_rect, QColor("#FFFFFF"))
        return

    if not show_transparent_grid:
        return

    tile_size = 20
    light = QColor("#F0F0F0")
    dark = QColor("#E1E1E1")
    for row in range(0, int_rect.height(), tile_size):
        for col in range(0, int_rect.width(), tile_size):
            color = light if (row // tile_size + col // tile_size) % 2 == 0 else dark
            painter.fillRect(QRect(col, row, tile_size, tile_size), color)


def _draw_messages(
    painter: QPainter,
    rect: QRectF,
    members: dict[str, Member],
    messages: list[Message],
    style: StyleConfig,
) -> None:
    font = QFont()
    font.setPointSize(style.font_size)
    painter.setFont(font)
    metrics = QFontMetrics(font)

    margin = 28
    width = int(rect.width())
    height = int(rect.height())
    content_width = max(200, width - margin * 2)
    bubble_max_width = int(content_width * 0.68)
    avatar_size = style.avatar_size

    current_bottom = height - margin
    visible_messages = messages[-12:]

    for message in reversed(visible_messages):
        layout = _message_layout(metrics, bubble_max_width, avatar_size, message)
        current_bottom -= int(layout["height"])
        bubble_rect = QRectF(layout["bubble_rect"])
        avatar_rect = QRectF(layout["avatar_rect"])
        text_rect = QRectF(layout["text_rect"])

        if message.perspective == "self":
            shift = width - margin - int(layout["total_width"])
            bubble_rect.translate(shift, current_bottom)
            avatar_rect.translate(shift, current_bottom)
            text_rect.translate(shift, current_bottom)
        elif message.perspective == "system":
            shift = int((width - int(layout["total_width"])) / 2)
            bubble_rect.translate(shift, current_bottom)
            text_rect.translate(shift, current_bottom)
        else:
            bubble_rect.translate(margin, current_bottom)
            avatar_rect.translate(margin, current_bottom)
            text_rect.translate(margin, current_bottom)

        _draw_message_row(painter, members, style, message, bubble_rect, avatar_rect, text_rect)
        current_bottom -= style.message_spacing

        if current_bottom < margin:
            break


def _message_layout(
    metrics: QFontMetrics,
    bubble_max_width: int,
    avatar_size: int,
    message: Message,
) -> dict[str, object]:
    if message.perspective == "system":
        return _system_layout(metrics, bubble_max_width, message)
    if message.message_type == "sticker":
        return _sticker_layout(metrics, bubble_max_width, avatar_size, message)

    padding_x = 16
    padding_y = 12
    spacing = 10

    text_rect = metrics.boundingRect(
        QRect(0, 0, bubble_max_width - padding_x * 2, 1000),
        Qt.TextFlag.TextWordWrap,
        message.content,
    )
    bubble_width = text_rect.width() + padding_x * 2
    bubble_height = max(text_rect.height() + padding_y * 2, avatar_size - 6)
    row_height = max(avatar_size, bubble_height)
    total_width = avatar_size + spacing + bubble_width

    if message.perspective == "self":
        bubble_rect = QRectF(0, row_height - bubble_height, bubble_width, bubble_height)
        avatar_rect = QRectF(bubble_width + spacing, row_height - avatar_size, avatar_size, avatar_size)
        text_draw_rect = QRectF(
            bubble_rect.left() + padding_x,
            bubble_rect.top() + padding_y,
            bubble_rect.width() - padding_x * 2,
            bubble_rect.height() - padding_y * 2,
        )
    else:
        avatar_rect = QRectF(0, row_height - avatar_size, avatar_size, avatar_size)
        bubble_rect = QRectF(avatar_size + spacing, row_height - bubble_height, bubble_width, bubble_height)
        text_draw_rect = QRectF(
            bubble_rect.left() + padding_x,
            bubble_rect.top() + padding_y,
            bubble_rect.width() - padding_x * 2,
            bubble_rect.height() - padding_y * 2,
        )

    return {
        "height": row_height,
        "total_width": total_width,
        "bubble_rect": bubble_rect,
        "avatar_rect": avatar_rect,
        "text_rect": text_draw_rect,
    }


def _system_layout(
    metrics: QFontMetrics,
    bubble_max_width: int,
    message: Message,
) -> dict[str, object]:
    padding_x = 18
    padding_y = 8

    text_rect = metrics.boundingRect(
        QRect(0, 0, bubble_max_width, 1000),
        Qt.TextFlag.TextWordWrap,
        message.content,
    )
    bubble_width = min(bubble_max_width, text_rect.width() + padding_x * 2)
    bubble_height = text_rect.height() + padding_y * 2

    bubble_rect = QRectF(0, 0, bubble_width, bubble_height)
    text_draw_rect = QRectF(
        padding_x,
        padding_y,
        bubble_width - padding_x * 2,
        bubble_height - padding_y * 2,
    )

    return {
        "height": bubble_height,
        "total_width": bubble_width,
        "bubble_rect": bubble_rect,
        "avatar_rect": QRectF(),
        "text_rect": text_draw_rect,
    }


def _sticker_layout(
    metrics: QFontMetrics,
    bubble_max_width: int,
    avatar_size: int,
    message: Message,
) -> dict[str, object]:
    spacing = 10
    sticker_height = max(metrics.lineSpacing() * 3, 48)
    sticker_width = min(_sticker_target_width(message, sticker_height), bubble_max_width)
    row_height = max(avatar_size, sticker_height)
    total_width = avatar_size + spacing + sticker_width

    if message.perspective == "self":
        sticker_rect = QRectF(0, row_height - sticker_height, sticker_width, sticker_height)
        avatar_rect = QRectF(sticker_width + spacing, row_height - avatar_size, avatar_size, avatar_size)
    else:
        avatar_rect = QRectF(0, row_height - avatar_size, avatar_size, avatar_size)
        sticker_rect = QRectF(avatar_size + spacing, row_height - sticker_height, sticker_width, sticker_height)

    return {
        "height": row_height,
        "total_width": total_width,
        "bubble_rect": sticker_rect,
        "avatar_rect": avatar_rect,
        "text_rect": QRectF(),
    }


def _draw_message_row(
    painter: QPainter,
    members: dict[str, Member],
    style: StyleConfig,
    message: Message,
    bubble_rect: QRectF,
    avatar_rect: QRectF,
    text_rect: QRectF,
) -> None:
    if message.perspective == "system":
        _draw_system_message_row(painter, message, bubble_rect, text_rect)
        return
    if message.message_type == "sticker":
        _draw_sticker_row(painter, members, message, bubble_rect, avatar_rect)
        return

    bubble_color = QColor(style.self_bubble_color if message.perspective == "self" else style.other_bubble_color)
    text_color = QColor(style.self_text_color if message.perspective == "self" else style.other_text_color)

    bubble_path = QPainterPath()
    bubble_path.addRoundedRect(bubble_rect, style.bubble_radius, style.bubble_radius)
    painter.fillPath(bubble_path, bubble_color)

    pen = QPen(QColor("#D8D8D8"))
    pen.setWidth(1)
    painter.setPen(Qt.PenStyle.NoPen if message.perspective == "self" else pen)
    if message.perspective != "self":
        painter.drawPath(bubble_path)

    _draw_avatar(painter, members, message.sender_id, avatar_rect)

    painter.setPen(text_color)
    option = QTextOption()
    option.setWrapMode(QTextOption.WrapMode.WordWrap)
    painter.drawText(text_rect, message.content, option)


def _draw_system_message_row(
    painter: QPainter,
    message: Message,
    bubble_rect: QRectF,
    text_rect: QRectF,
) -> None:
    bubble_path = QPainterPath()
    bubble_path.addRoundedRect(bubble_rect, 14, 14)
    painter.fillPath(bubble_path, QColor("#D9D9D9"))

    painter.setPen(QColor("#555555"))
    option = QTextOption()
    option.setWrapMode(QTextOption.WrapMode.WordWrap)
    option.setAlignment(Qt.AlignmentFlag.AlignCenter)
    painter.drawText(text_rect, message.content, option)


def _draw_sticker_row(
    painter: QPainter,
    members: dict[str, Member],
    message: Message,
    sticker_rect: QRectF,
    avatar_rect: QRectF,
) -> None:
    _draw_avatar(painter, members, message.sender_id, avatar_rect)

    sticker_image = _load_sticker_image(message.sticker_name)
    if sticker_image.isNull():
        _draw_sticker_placeholder(painter, sticker_rect)
        return

    pixmap = QPixmap.fromImage(sticker_image)
    rounded = QPainterPath()
    rounded.addRoundedRect(sticker_rect, 16, 16)
    painter.save()
    try:
        painter.setClipPath(rounded)
        painter.drawPixmap(sticker_rect.toRect(), pixmap, pixmap.rect())
    finally:
        painter.restore()


def _draw_sticker_placeholder(painter: QPainter, sticker_rect: QRectF) -> None:
    placeholder = QPainterPath()
    placeholder.addRoundedRect(sticker_rect, 16, 16)
    painter.fillPath(placeholder, QColor("#EFEFEF"))
    painter.setPen(QColor("#666666"))
    painter.drawText(sticker_rect, Qt.AlignmentFlag.AlignCenter, "表情缺失")


def _draw_avatar(
    painter: QPainter,
    members: dict[str, Member],
    member_id: str,
    avatar_rect: QRectF,
) -> None:
    member = members.get(member_id, Member(member_id=member_id))
    avatar_path = resolve_avatar_path(member.avatar_path)

    painter.save()
    try:
        clip_path = QPainterPath()
        clip_path.addEllipse(avatar_rect)
        painter.setClipPath(clip_path)

        if avatar_path is not None and avatar_path.exists():
            reader = QImageReader(str(avatar_path))
            image = reader.read()
            if not image.isNull():
                pixmap = QPixmap.fromImage(image)
                painter.drawPixmap(avatar_rect.toRect(), pixmap, pixmap.rect())
            else:
                _draw_avatar_placeholder(painter, member_id, avatar_rect)
        else:
            _draw_avatar_placeholder(painter, member_id, avatar_rect)
    finally:
        painter.restore()

    painter.setPen(QPen(QColor("#FFFFFF"), 2))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(avatar_rect)


def _draw_avatar_placeholder(painter: QPainter, member_id: str, avatar_rect: QRectF) -> None:
    color = _color_for_member(member_id)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawEllipse(avatar_rect)
    painter.setPen(QColor("#FFFFFF"))
    font = painter.font()
    font.setBold(True)
    font.setPointSize(max(10, int(avatar_rect.height() * 0.28)))
    painter.setFont(font)
    painter.drawText(avatar_rect, Qt.AlignmentFlag.AlignCenter, (member_id[:1] or "?").upper())


def _color_for_member(member_id: str) -> QColor:
    digest = hashlib.md5(member_id.encode("utf-8"), usedforsecurity=False).hexdigest()
    return QColor(f"#{digest[:6]}")


def _sticker_target_width(message: Message, target_height: int) -> int:
    sticker_image = _load_sticker_image(message.sticker_name)
    if sticker_image.isNull() or sticker_image.height() <= 0:
        return target_height
    return max(48, int(round(sticker_image.width() * (target_height / sticker_image.height()))))


def _load_sticker_image(sticker_name: str) -> QImage:
    if not sticker_name:
        return QImage()
    try:
        path = emo_path(sticker_name)
    except ValueError:
        return QImage()
    if not path.exists():
        return QImage()

    reader = QImageReader(str(path))
    return reader.read()
