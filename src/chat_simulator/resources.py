from __future__ import annotations

import re
from pathlib import Path

from PIL import Image, UnidentifiedImageError


PROJECT_ROOT = Path(__file__).resolve().parents[2]
RESOURCE_DIR = PROJECT_ROOT / "resource"
EMO_DIR = RESOURCE_DIR / "Emo"
HEAD_DIR = RESOURCE_DIR / "head"

EMO_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}
AVATAR_RELATIVE_ROOT = Path("resource/head")


def list_emo_files() -> list[str]:
    if not EMO_DIR.exists():
        return []
    return sorted(
        file.name
        for file in EMO_DIR.iterdir()
        if file.is_file() and file.suffix.lower() in EMO_EXTENSIONS
    )


def emo_path(name: str) -> Path:
    candidate = (EMO_DIR / name).resolve()
    emo_root = EMO_DIR.resolve()
    if emo_root not in candidate.parents:
        raise ValueError("表情包资源必须来自 resource/Emo 目录")
    return candidate


def has_emo(name: str) -> bool:
    if not name:
        return False
    try:
        path = emo_path(name)
    except ValueError:
        return False
    return path.exists() and path.is_file()


def resolve_project_path(path_value: str) -> Path:
    candidate = Path(path_value).expanduser()
    if candidate.is_absolute():
        return candidate.resolve()
    return (PROJECT_ROOT / candidate).resolve()


def resolve_avatar_path(path_value: str) -> Path | None:
    if not path_value:
        return None
    return resolve_project_path(path_value)


def normalize_avatar_path_for_storage(path_value: str) -> str:
    normalized = path_value.strip()
    if not normalized:
        return ""

    resolved = resolve_avatar_path(normalized)
    if resolved is None:
        return ""

    migrated_candidate = HEAD_DIR / resolved.name
    if migrated_candidate.exists() and migrated_candidate.is_file():
        return (AVATAR_RELATIVE_ROOT / resolved.name).as_posix()

    try:
        relative = resolved.relative_to(PROJECT_ROOT)
    except ValueError:
        return normalized

    return relative.as_posix()


def store_member_avatar(source_path: str, member_id: str) -> str:
    resolved_source = resolve_project_path(source_path.strip())
    if not resolved_source.exists() or not resolved_source.is_file():
        raise FileNotFoundError(f"头像文件不存在: {resolved_source}")

    target_name = f"{_sanitize_member_id(member_id)}_avatar.png"
    relative_target = AVATAR_RELATIVE_ROOT / target_name
    target_path = PROJECT_ROOT / relative_target
    HEAD_DIR.mkdir(parents=True, exist_ok=True)

    if resolved_source == target_path and target_path.exists():
        return relative_target.as_posix()

    try:
        with Image.open(resolved_source) as image:
            image.save(target_path, format="PNG")
    except (OSError, UnidentifiedImageError) as exc:
        raise ValueError(f"无法读取头像图片: {resolved_source}") from exc

    return relative_target.as_posix()


def _sanitize_member_id(member_id: str) -> str:
    normalized = member_id.strip()
    sanitized = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", normalized, flags=re.UNICODE).strip("_")
    return sanitized or "member"
