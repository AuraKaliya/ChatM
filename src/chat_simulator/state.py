from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from .models import AppSettingsData, Member, Message, ProjectData, RESERVED_MEMBER_IDS, StyleConfig
from .storage import AppSettingsStorageError, load_app_settings, save_app_settings


class AppState(QObject):
    members_changed = Signal()
    messages_changed = Signal()
    style_changed = Signal()
    script_changed = Signal()
    status_message = Signal(str)

    def __init__(self, settings_path: str | Path | None = None) -> None:
        super().__init__()
        self.project = ProjectData()
        self.settings = AppSettingsData()
        self.settings_path = Path(settings_path) if settings_path is not None else Path("data/app_settings.json")
        self.last_activity_at: float | None = None
        self._load_or_init_settings()

    @property
    def members(self) -> dict[str, Member]:
        return self.settings.members

    @property
    def messages(self) -> list[Message]:
        return self.project.messages

    @property
    def script_events(self) -> list[Message]:
        return self.project.script_events

    @property
    def script_path(self) -> str:
        return self.project.script_path

    @property
    def style(self) -> StyleConfig:
        return self.settings.style

    def _load_or_init_settings(self) -> None:
        try:
            self.settings = load_app_settings(self.settings_path)
        except AppSettingsStorageError:
            self.settings = AppSettingsData()

        self.settings.members = {
            member_id: member
            for member_id, member in self.settings.members.items()
            if member_id not in RESERVED_MEMBER_IDS
        }

        if not self.settings.members:
            self.settings.members = {
                "me": Member(member_id="me"),
                "user_a": Member(member_id="user_a"),
            }

        self._save_global_settings()

    def upsert_member(self, member: Member) -> None:
        if member.member_id in RESERVED_MEMBER_IDS:
            self.status_message.emit(f"保留成员 ID 不可用: {member.member_id}")
            return
        self.settings.members[member.member_id] = member
        self._save_global_settings()
        self.members_changed.emit()
        self.status_message.emit(f"成员已保存: {member.member_id}")

    def remove_member(self, member_id: str) -> None:
        if member_id in RESERVED_MEMBER_IDS:
            self.status_message.emit(f"保留成员 ID 不可删除: {member_id}")
            return
        if member_id not in self.settings.members:
            return
        del self.settings.members[member_id]
        self._save_global_settings()
        self.members_changed.emit()
        self.status_message.emit(f"成员已删除: {member_id}")

    def add_message(self, message: Message) -> None:
        self.project.messages.append(message)
        self.last_activity_at = time.monotonic()
        self.messages_changed.emit()
        self.status_message.emit(f"消息已添加: {message.sender_id}")

    def update_message(self, index: int, message: Message) -> bool:
        if not self._valid_message_index(index):
            return False
        self.project.messages[index] = message
        self.last_activity_at = time.monotonic()
        self.messages_changed.emit()
        self.status_message.emit(f"消息已更新: #{index + 1}")
        return True

    def remove_message(self, index: int) -> bool:
        if not self._valid_message_index(index):
            return False
        del self.project.messages[index]
        self.last_activity_at = time.monotonic() if self.project.messages else None
        self.messages_changed.emit()
        self.status_message.emit(f"消息已删除: #{index + 1}")
        return True

    def move_message(self, index: int, offset: int) -> int | None:
        if not self._valid_message_index(index):
            return None

        new_index = index + offset
        if new_index < 0 or new_index >= len(self.project.messages):
            return None

        message = self.project.messages.pop(index)
        self.project.messages.insert(new_index, message)
        self.messages_changed.emit()
        self.status_message.emit(f"消息已移动到位置: #{new_index + 1}")
        return new_index

    def replace_messages(self, messages: list[Message]) -> None:
        self.project.messages = list(messages)
        self.last_activity_at = time.monotonic() if messages else None
        self.messages_changed.emit()

    def reset_project(self) -> None:
        self.project = ProjectData()
        self.last_activity_at = None
        self.messages_changed.emit()
        self.script_changed.emit()
        self.status_message.emit("已新建项目")

    def load_project(self, project: ProjectData) -> None:
        self.project = project
        self.last_activity_at = time.monotonic() if project.messages else None
        self.messages_changed.emit()
        self.script_changed.emit()
        self.status_message.emit("项目已载入")

    def clear_messages(self) -> None:
        self.project.messages.clear()
        self.last_activity_at = None
        self.messages_changed.emit()
        self.status_message.emit("消息已清空")

    def set_script_events(self, events: list[Message], script_path: str | None = None) -> None:
        self.project.script_events = list(events)
        if script_path is not None:
            self.project.script_path = script_path
        self.script_changed.emit()
        self.status_message.emit(f"已载入剧本，共 {len(events)} 条消息")

    def shift_script_events_from(self, index: int, delta: float) -> bool:
        if not 0 <= index < len(self.project.script_events):
            return False

        target = self.project.script_events[index]
        if target.timestamp is None:
            return False

        if index > 0:
            previous_timestamp = self.project.script_events[index - 1].timestamp
            if previous_timestamp is not None and target.timestamp + delta < previous_timestamp:
                return False
        elif target.timestamp + delta < 0:
            return False

        updated_events: list[Message] = []
        for current_index, event in enumerate(self.project.script_events):
            timestamp = event.timestamp
            if current_index >= index and timestamp is not None:
                timestamp = round(timestamp + delta, 2)

            updated_events.append(
                Message(
                    sender_id=event.sender_id,
                    perspective=event.perspective,
                    content=event.content,
                    timestamp=timestamp,
                    message_type=event.message_type,
                    sticker_name=event.sticker_name,
                )
            )

        self.project.script_events = updated_events
        self.script_changed.emit()
        self.status_message.emit(f"已调整剧本时间，从第 {index + 1} 条开始整体平移 {delta:+.2f}s")
        return True

    def update_style(self, **kwargs: object) -> None:
        for key, value in kwargs.items():
            if hasattr(self.settings.style, key):
                setattr(self.settings.style, key, value)
        self._save_global_settings()
        self.style_changed.emit()
        self.status_message.emit("样式已更新")

    def _valid_message_index(self, index: int) -> bool:
        return 0 <= index < len(self.project.messages)

    def _save_global_settings(self) -> None:
        save_app_settings(self.settings_path, self.settings)
