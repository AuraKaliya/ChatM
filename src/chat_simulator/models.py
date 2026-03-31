from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


SYSTEM_SENDER_ID = "server"
RESERVED_MEMBER_IDS = frozenset({SYSTEM_SENDER_ID})


Perspective = Literal["self", "other", "system"]
BackgroundMode = Literal["white", "transparent"]
MessageType = Literal["text", "sticker"]


@dataclass(slots=True)
class Member:
    member_id: str
    avatar_path: str = ""


@dataclass(slots=True)
class Message:
    sender_id: str
    perspective: Perspective
    content: str
    timestamp: float | None = None
    message_type: MessageType = "text"
    sticker_name: str = ""


@dataclass(slots=True)
class StyleConfig:
    background_mode: BackgroundMode = "white"
    self_bubble_color: str = "#95EC69"
    other_bubble_color: str = "#FFFFFF"
    self_text_color: str = "#000000"
    other_text_color: str = "#000000"
    font_size: int = 20
    avatar_size: int = 44
    bubble_radius: int = 18
    message_spacing: int = 12
    canvas_width: int = 720
    canvas_height: int = 1280
    idle_hide_delay: float = 3.0
    fade_in_duration: float = 0.25
    fade_out_duration: float = 0.40


@dataclass(slots=True)
class ProjectData:
    messages: list[Message] = field(default_factory=list)
    script_events: list[Message] = field(default_factory=list)
    script_path: str = ""


@dataclass(slots=True)
class AppSettingsData:
    members: dict[str, Member] = field(default_factory=dict)
    style: StyleConfig = field(default_factory=StyleConfig)
