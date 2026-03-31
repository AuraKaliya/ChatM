from __future__ import annotations

from pathlib import Path

from .models import Message, SYSTEM_SENDER_ID
from .resources import has_emo


class ScriptParseError(ValueError):
    """Raised when the script file cannot be parsed."""


def parse_script_text(raw_text: str) -> list[Message]:
    events: list[Message] = []

    for index, line in enumerate(raw_text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        parts = stripped.split("|", 3)
        if len(parts) != 4:
            raise ScriptParseError(f"第 {index} 行格式错误，必须包含 4 列")

        timestamp_text, sender_id, perspective, content = (part.strip() for part in parts)

        try:
            timestamp = float(timestamp_text)
        except ValueError as exc:
            raise ScriptParseError(f"第 {index} 行时间格式错误: {timestamp_text}") from exc

        if timestamp < 0:
            raise ScriptParseError(f"第 {index} 行时间不能小于 0")

        if perspective not in {"self", "other", "system"}:
            raise ScriptParseError(f"第 {index} 行视角必须为 self 或 other")

        if not sender_id:
            raise ScriptParseError(f"第 {index} 行发送者 ID 不能为空")
        if perspective == "system" and sender_id != SYSTEM_SENDER_ID:
            raise ScriptParseError(f"system sender_id must be {SYSTEM_SENDER_ID} at line {index}")
        if perspective != "system" and sender_id == SYSTEM_SENDER_ID:
            raise ScriptParseError(f"{SYSTEM_SENDER_ID} is reserved for system messages at line {index}")

        if not content:
            raise ScriptParseError(f"第 {index} 行消息内容不能为空")

        message_type = "text"
        sticker_name = ""
        if content.startswith("[emo]"):
            if perspective == "system":
                raise ScriptParseError(f"system messages only support text at line {index}")
            sticker_name = content[5:].strip()
            if not sticker_name:
                raise ScriptParseError(f"第 {index} 行表情包名称不能为空")
            if not has_emo(sticker_name):
                raise ScriptParseError(f"第 {index} 行表情包不存在: {sticker_name}")
            message_type = "sticker"

        events.append(
            Message(
                sender_id=sender_id,
                perspective=perspective,  # type: ignore[arg-type]
                content=content if message_type == "text" else sticker_name,
                timestamp=timestamp,
                message_type=message_type,  # type: ignore[arg-type]
                sticker_name=sticker_name,
            )
        )

    return sorted(events, key=lambda item: (item.timestamp or 0.0))


def load_script_file(path: str | Path) -> list[Message]:
    script_path = Path(path)
    raw_text = script_path.read_text(encoding="utf-8")
    return parse_script_text(raw_text)


def dump_script_text(events: list[Message], precision: int = 2) -> str:
    validate_script_messages(events)
    lines = []
    for event in events:
        timestamp = 0.0 if event.timestamp is None else event.timestamp
        content = event.content
        if event.message_type == "sticker":
            content = f"[emo]{event.sticker_name}"
        lines.append(
            f"{timestamp:.{precision}f}|{event.sender_id}|{event.perspective}|{content}"
        )
    return "\n".join(lines) + ("\n" if lines else "")


def save_script_file(path: str | Path, events: list[Message], precision: int = 2) -> None:
    script_path = Path(path)
    script_path.write_text(dump_script_text(events, precision=precision), encoding="utf-8")


def validate_script_messages(events: list[Message]) -> None:
    previous_timestamp = -1.0
    for index, event in enumerate(events, start=1):
        if event.timestamp is None:
            raise ScriptParseError(f"第 {index} 条消息缺少时间，无法导出剧本")
        if event.timestamp < 0:
            raise ScriptParseError(f"第 {index} 条消息时间不能小于 0")
        if event.timestamp < previous_timestamp:
            raise ScriptParseError(f"第 {index} 条消息时间小于上一条，剧本时间必须递增")
        if not event.sender_id.strip():
            raise ScriptParseError(f"第 {index} 条消息发送者不能为空")
        if event.perspective not in {"self", "other", "system"}:
            raise ScriptParseError(f"第 {index} 条消息视角无效")
        if event.perspective == "system" and event.sender_id != SYSTEM_SENDER_ID:
            raise ScriptParseError(f"system sender_id must be {SYSTEM_SENDER_ID} at item {index}")
        if event.perspective != "system" and event.sender_id == SYSTEM_SENDER_ID:
            raise ScriptParseError(f"{SYSTEM_SENDER_ID} is reserved for system messages at item {index}")
        if event.message_type not in {"text", "sticker"}:
            raise ScriptParseError(f"第 {index} 条消息类型无效")
        if event.perspective == "system" and event.message_type != "text":
            raise ScriptParseError(f"system messages only support text at item {index}")
        if event.message_type == "sticker":
            if not event.sticker_name.strip():
                raise ScriptParseError(f"第 {index} 条表情包消息缺少名称")
            if not has_emo(event.sticker_name):
                raise ScriptParseError(f"第 {index} 条表情包不存在: {event.sticker_name}")
        previous_timestamp = event.timestamp
