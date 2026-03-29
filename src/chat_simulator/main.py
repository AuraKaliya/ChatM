from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

from .player import ScriptPlayer
from .state import AppState
from .ui.main_window import MainWindow


def _set_application_font(app: QApplication) -> None:
    preferred_families = [
        "Microsoft YaHei UI",
        "Microsoft YaHei",
        "PingFang SC",
        "Noto Sans CJK SC",
        "SimHei",
        "SimSun",
    ]
    available_families = set(QFontDatabase.families())
    for family in preferred_families:
        if family in available_families:
            app.setFont(QFont(family, 10))
            return


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Chat Simulator")
    _set_application_font(app)

    state = AppState(settings_path=Path("data/app_settings.json"))
    player = ScriptPlayer(state)
    window = MainWindow(state, player)
    window.show()

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
