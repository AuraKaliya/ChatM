from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from .models import AppSettingsData, Member, Message, ProjectData, SYSTEM_SENDER_ID, StyleConfig
from .resources import has_emo, normalize_avatar_path_for_storage


class ProjectStorageError(ValueError):
    """Raised when project data cannot be loaded."""


class AppSettingsStorageError(ValueError):
    """Raised when app settings data cannot be loaded."""


def project_to_dict(project: ProjectData) -> dict[str, object]:
    return {
        "messages": [asdict(message) for message in project.messages],
        "script_events": [asdict(message) for message in project.script_events],
        "script_path": project.script_path,
    }


def save_project(path: str | Path, project: ProjectData) -> None:
    file_path = Path(path)
    payload = project_to_dict(project)
    file_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def load_project(path: str | Path) -> ProjectData:
    file_path = Path(path)

    try:
        payload = json.loads(file_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ProjectStorageError(f"无法读取项目文件: {file_path}") from exc
    except json.JSONDecodeError as exc:
        raise ProjectStorageError(f"项目文件不是有效的 JSON: {file_path}") from exc

    if not isinstance(payload, dict):
        raise ProjectStorageError("项目文件格式错误，顶层必须是对象")

    messages_raw = payload.get("messages", [])
    script_events_raw = payload.get("script_events", [])
    script_path = payload.get("script_path", "")

    if not isinstance(messages_raw, list):
        raise ProjectStorageError("messages 字段必须是数组")
    if not isinstance(script_events_raw, list):
        raise ProjectStorageError("script_events 字段必须是数组")
    if not isinstance(script_path, str):
        raise ProjectStorageError("script_path 字段必须是字符串")

    project = ProjectData(
        messages=[_parse_message(item) for item in messages_raw],
        script_events=[_parse_message(item) for item in script_events_raw],
        script_path=script_path,
    )
    return project


def app_settings_to_dict(settings: AppSettingsData) -> dict[str, object]:
    return {
        "members": [asdict(member) for member in settings.members.values()],
        "style": asdict(settings.style),
    }


def save_app_settings(path: str | Path, settings: AppSettingsData) -> None:
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    payload = app_settings_to_dict(settings)
    file_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def load_app_settings(path: str | Path) -> AppSettingsData:
    file_path = Path(path)

    try:
        payload = json.loads(file_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise AppSettingsStorageError(f"无法读取全局设置文件: {file_path}") from exc
    except json.JSONDecodeError as exc:
        raise AppSettingsStorageError(f"全局设置文件不是有效的 JSON: {file_path}") from exc

    if not isinstance(payload, dict):
        raise AppSettingsStorageError("全局设置文件格式错误，顶层必须是对象")

    members_raw = payload.get("members", [])
    style_raw = payload.get("style", {})

    if not isinstance(members_raw, list):
        raise AppSettingsStorageError("members 字段必须是数组")
    if not isinstance(style_raw, dict):
        raise AppSettingsStorageError("style 字段必须是对象")

    members = [_parse_member(item, AppSettingsStorageError) for item in members_raw]
    return AppSettingsData(
        members={member.member_id: member for member in members},
        style=_parse_style(style_raw),
    )


def _parse_member(raw: object, error_type: type[ValueError] = ProjectStorageError) -> Member:
    if not isinstance(raw, dict):
        raise error_type("成员数据格式错误")

    member_id = raw.get("member_id", "")
    avatar_path = raw.get("avatar_path", "")
    if not isinstance(member_id, str) or not member_id.strip():
        raise error_type("成员 member_id 不能为空")
    if not isinstance(avatar_path, str):
        raise error_type("成员 avatar_path 必须是字符串")

    return Member(
        member_id=member_id.strip(),
        avatar_path=normalize_avatar_path_for_storage(avatar_path),
    )


def _parse_message(raw: object) -> Message:
    if not isinstance(raw, dict):
        raise ProjectStorageError("消息数据格式错误")

    sender_id = raw.get("sender_id", "")
    perspective = raw.get("perspective", "")
    content = raw.get("content", "")
    timestamp = raw.get("timestamp", None)
    message_type = raw.get("message_type", "text")
    sticker_name = raw.get("sticker_name", "")

    if not isinstance(sender_id, str) or not sender_id.strip():
        raise ProjectStorageError("消息 sender_id 不能为空")
    if perspective not in {"self", "other", "system"}:
        raise ProjectStorageError("消息 perspective 必须是 self 或 other")
    if not isinstance(content, str):
        raise ProjectStorageError("消息 content 必须是字符串")
    if timestamp is not None and not isinstance(timestamp, (int, float)):
        raise ProjectStorageError("消息 timestamp 必须是数字或 null")
    if message_type not in {"text", "sticker"}:
        raise ProjectStorageError("消息 message_type 必须是 text 或 sticker")
    if not isinstance(sticker_name, str):
        raise ProjectStorageError("消息 sticker_name 必须是字符串")
    if message_type == "sticker" and not sticker_name.strip():
        raise ProjectStorageError("表情包消息缺少 sticker_name")
    if message_type == "sticker" and not has_emo(sticker_name.strip()):
        raise ProjectStorageError(f"表情包资源不存在: {sticker_name}")

    if perspective == "system" and sender_id.strip() != SYSTEM_SENDER_ID:
        raise ProjectStorageError(f"system sender_id must be {SYSTEM_SENDER_ID}")
    if perspective != "system" and sender_id.strip() == SYSTEM_SENDER_ID:
        raise ProjectStorageError(f"{SYSTEM_SENDER_ID} is reserved for system messages")
    if perspective == "system" and message_type != "text":
        raise ProjectStorageError("system messages only support text")

    return Message(
        sender_id=sender_id.strip(),
        perspective=perspective,
        content=content,
        timestamp=None if timestamp is None else float(timestamp),
        message_type=message_type,
        sticker_name=sticker_name.strip(),
    )


def _parse_style(raw: dict[str, object]) -> StyleConfig:
    style = StyleConfig()
    for key, value in raw.items():
        if not hasattr(style, key):
            continue
        setattr(style, key, value)
    return style
