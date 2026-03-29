from __future__ import annotations

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
RESOURCE_DIR = PROJECT_ROOT / "resource"
EMO_DIR = RESOURCE_DIR / "Emo"

EMO_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}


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
