from __future__ import annotations

import time

from PySide6.QtCore import QTimer
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from ..renderer import draw_chat_scene
from ..state import AppState


class ChatPreviewWidget(QWidget):
    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        self._display_opacity = 0.0
        self._last_tick = time.monotonic()
        self.setMinimumSize(460, 780)

        self._animation_timer = QTimer(self)
        self._animation_timer.setInterval(33)
        self._animation_timer.timeout.connect(self._advance_opacity)
        self._animation_timer.start()

        self.state.messages_changed.connect(self.update)
        self.state.members_changed.connect(self.update)
        self.state.style_changed.connect(self.update)

    def _advance_opacity(self) -> None:
        now = time.monotonic()
        delta = max(0.001, now - self._last_tick)
        self._last_tick = now

        target = self._target_opacity(now)
        duration = (
            max(0.01, self.state.style.fade_in_duration)
            if target > self._display_opacity
            else max(0.01, self.state.style.fade_out_duration)
        )
        step = delta / duration

        if target > self._display_opacity:
            self._display_opacity = min(target, self._display_opacity + step)
        elif target < self._display_opacity:
            self._display_opacity = max(target, self._display_opacity - step)

        self.update()

    def _target_opacity(self, now: float) -> float:
        last_activity = self.state.last_activity_at
        if last_activity is None or not self.state.messages:
            return 0.0

        idle_elapsed = now - last_activity
        if idle_elapsed <= self.state.style.idle_hide_delay:
            return 1.0
        return 0.0

    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        try:
            draw_chat_scene(
                painter,
                self.rect(),
                self.state.members,
                self.state.messages,
                self.state.style,
                self._display_opacity,
                show_transparent_grid=self.state.style.background_mode == "transparent",
            )
        finally:
            painter.end()
