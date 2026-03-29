from __future__ import annotations

import io
import json
import math
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable

from PIL import Image
from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtWidgets import QApplication

from .models import Member, Message, StyleConfig
from .renderer import render_chat_image


@dataclass(slots=True)
class FrameSnapshot:
    index: int
    time: float
    messages: list[Message]
    opacity: float


@dataclass(slots=True)
class PngExportSettings:
    output_dir: str
    fps: int = 30
    tail_padding: float = 1.0
    file_prefix: str = "frame"


@dataclass(slots=True)
class Mp4ExportSettings:
    output_path: str
    ffmpeg_path: str = "ffmpeg"
    fps: int = 30
    tail_padding: float = 1.0
    file_prefix: str = "frame"
    crf: int = 18
    preset: str = "medium"


@dataclass(slots=True)
class GifExportSettings:
    output_path: str
    fps: int = 15
    tail_padding: float = 1.0
    loop: int = 0


@dataclass(slots=True)
class DavinciExportSettings:
    output_root_dir: str
    clip_name: str
    fps: int = 30
    tail_padding: float = 1.0


def build_frame_snapshots(
    events: list[Message],
    style: StyleConfig,
    fps: int,
    tail_padding: float,
) -> list[FrameSnapshot]:
    if not events:
        raise ValueError("没有可导出的剧本消息")
    if fps <= 0:
        raise ValueError("FPS 必须大于 0")

    ordered_events = sorted(events, key=lambda item: (item.timestamp or 0.0))
    end_time = (ordered_events[-1].timestamp or 0.0) + style.idle_hide_delay + style.fade_out_duration + tail_padding
    frame_count = max(1, int(math.floor(end_time * fps)) + 1)

    snapshots: list[FrameSnapshot] = []
    active_messages: list[Message] = []
    next_index = 0
    last_activity_time: float | None = None
    opacity = 0.0
    dt = 1.0 / fps

    for frame_index in range(frame_count):
        current_time = frame_index / fps

        while next_index < len(ordered_events):
            event = ordered_events[next_index]
            if (event.timestamp or 0.0) > current_time + 1e-9:
                break
            active_messages.append(event)
            last_activity_time = event.timestamp or 0.0
            next_index += 1

        target = _target_opacity(active_messages, last_activity_time, current_time, style)
        if target > opacity:
            opacity = min(target, opacity + dt / max(0.01, style.fade_in_duration))
        elif target < opacity:
            opacity = max(target, opacity - dt / max(0.01, style.fade_out_duration))

        snapshots.append(
            FrameSnapshot(
                index=frame_index,
                time=current_time,
                messages=list(active_messages),
                opacity=opacity,
            )
        )

    return snapshots


def export_png_sequence(
    members: dict[str, Member],
    events: list[Message],
    style: StyleConfig,
    settings: PngExportSettings,
    progress_callback: Callable[[int, int], None] | None = None,
) -> int:
    output_dir = Path(settings.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    snapshots = build_frame_snapshots(events, style, settings.fps, settings.tail_padding)

    for snapshot in snapshots:
        image = render_chat_image(
            width=style.canvas_width,
            height=style.canvas_height,
            members=members,
            messages=snapshot.messages,
            style=style,
            opacity=snapshot.opacity,
            show_transparent_grid=False,
        )
        frame_path = output_dir / f"{settings.file_prefix}_{snapshot.index + 1:05d}.png"
        if not image.save(str(frame_path), "PNG"):
            raise OSError(f"无法写入导出帧: {frame_path}")

        if progress_callback is not None:
            progress_callback(snapshot.index + 1, len(snapshots))

        if snapshot.index % 10 == 0:
            QApplication.processEvents()

    return len(snapshots)


def export_mp4(
    members: dict[str, Member],
    events: list[Message],
    style: StyleConfig,
    settings: Mp4ExportSettings,
    progress_callback: Callable[[int, int], None] | None = None,
) -> Path:
    ffmpeg_executable = _resolve_ffmpeg(settings.ffmpeg_path)
    output_path = Path(settings.output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    video_style = style
    if style.background_mode == "transparent":
        video_style = replace(style, background_mode="white")

    with tempfile.TemporaryDirectory(prefix="chatm_mp4_", dir=str(output_path.parent)) as temp_dir:
        temp_png_settings = PngExportSettings(
            output_dir=temp_dir,
            fps=settings.fps,
            tail_padding=settings.tail_padding,
            file_prefix=settings.file_prefix,
        )
        frame_count = export_png_sequence(
            members=members,
            events=events,
            style=video_style,
            settings=temp_png_settings,
            progress_callback=progress_callback,
        )

        sequence_pattern = str(Path(temp_dir) / f"{settings.file_prefix}_%05d.png")
        command = [
            ffmpeg_executable,
            "-y",
            "-framerate",
            str(settings.fps),
            "-i",
            sequence_pattern,
            "-c:v",
            "libx264",
            "-preset",
            settings.preset,
            "-crf",
            str(settings.crf),
            "-pix_fmt",
            "yuv420p",
            str(output_path),
        ]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            stderr = result.stderr.strip() or result.stdout.strip() or "ffmpeg 执行失败"
            raise OSError(f"MP4 导出失败:\n{stderr}")

        if progress_callback is not None:
            progress_callback(frame_count, frame_count)

    return output_path


def export_gif(
    members: dict[str, Member],
    events: list[Message],
    style: StyleConfig,
    settings: GifExportSettings,
    progress_callback: Callable[[int, int], None] | None = None,
) -> Path:
    output_path = Path(settings.output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    gif_style = style
    if style.background_mode == "transparent":
        gif_style = replace(style, background_mode="white")

    snapshots = build_frame_snapshots(events, gif_style, settings.fps, settings.tail_padding)
    frames: list[Image.Image] = []

    for snapshot in snapshots:
        image = render_chat_image(
            width=gif_style.canvas_width,
            height=gif_style.canvas_height,
            members=members,
            messages=snapshot.messages,
            style=gif_style,
            opacity=snapshot.opacity,
            show_transparent_grid=False,
        )
        pil_image = _qimage_to_pil_image(image).convert("P", palette=Image.Palette.ADAPTIVE)
        frames.append(pil_image)

        if progress_callback is not None:
            progress_callback(snapshot.index + 1, len(snapshots))

        if snapshot.index % 10 == 0:
            QApplication.processEvents()

    if not frames:
        raise ValueError("没有可导出的 GIF 帧")

    frame_duration_ms = max(1, int(round(1000 / settings.fps)))
    first_frame, remaining_frames = frames[0], frames[1:]
    first_frame.save(
        output_path,
        format="GIF",
        save_all=True,
        append_images=remaining_frames,
        duration=frame_duration_ms,
        loop=settings.loop,
        optimize=False,
        disposal=2,
    )
    return output_path


def export_davinci_package(
    members: dict[str, Member],
    events: list[Message],
    style: StyleConfig,
    settings: DavinciExportSettings,
    progress_callback: Callable[[int, int], None] | None = None,
) -> Path:
    clip_name = _sanitize_clip_name(settings.clip_name)
    package_dir = Path(settings.output_root_dir) / clip_name
    package_dir.mkdir(parents=True, exist_ok=True)

    davinci_style = replace(style, background_mode="transparent")
    png_settings = PngExportSettings(
        output_dir=str(package_dir),
        fps=settings.fps,
        tail_padding=settings.tail_padding,
        file_prefix="frame",
    )
    frame_count = export_png_sequence(
        members=members,
        events=events,
        style=davinci_style,
        settings=png_settings,
        progress_callback=progress_callback,
    )

    info = {
        "clip_name": clip_name,
        "width": davinci_style.canvas_width,
        "height": davinci_style.canvas_height,
        "fps": settings.fps,
        "frame_count": frame_count,
        "has_alpha": True,
        "background_mode": "transparent",
        "file_pattern": "frame_%05d.png",
        "recommended_import_note": "Import as image sequence in DaVinci Resolve and match timeline FPS.",
    }
    info_path = package_dir / "export_info.json"
    info_path.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    return package_dir


def _target_opacity(
    messages: list[Message],
    last_activity_time: float | None,
    current_time: float,
    style: StyleConfig,
) -> float:
    if not messages or last_activity_time is None:
        return 0.0

    idle_elapsed = current_time - last_activity_time
    if idle_elapsed <= style.idle_hide_delay:
        return 1.0
    return 0.0


def _resolve_ffmpeg(ffmpeg_path: str) -> str:
    candidate = ffmpeg_path.strip() or "ffmpeg"
    resolved = shutil.which(candidate)
    if resolved:
        return resolved

    candidate_path = Path(candidate)
    if candidate_path.exists():
        return str(candidate_path)

    raise FileNotFoundError(
        "未找到 ffmpeg。请安装 ffmpeg，或在导出面板中填写 ffmpeg.exe 的完整路径。"
    )


def _qimage_to_pil_image(image) -> Image.Image:
    byte_array = QByteArray()
    buffer = QBuffer(byte_array)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    try:
        if not image.save(buffer, "PNG"):
            raise OSError("无法将帧图像转换为 GIF 图像")
    finally:
        buffer.close()
    return Image.open(io.BytesIO(bytes(byte_array))).convert("RGBA")


def _sanitize_clip_name(value: str) -> str:
    sanitized = re.sub(r'[<>:"/\\\\|?*]+', "_", value.strip())
    return sanitized or "shot_001"
