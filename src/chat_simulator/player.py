from __future__ import annotations

import time

from PySide6.QtCore import QObject, QTimer, Signal

from .models import Message
from .state import AppState


class ScriptPlayer(QObject):
    playback_time_changed = Signal(float)
    playing_changed = Signal(bool)

    def __init__(self, state: AppState) -> None:
        super().__init__()
        self.state = state
        self.events: list[Message] = []
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self._on_tick)
        self._start_monotonic = 0.0
        self._elapsed_before_pause = 0.0
        self._next_index = 0
        self._is_playing = False

    def load_events(self, events: list[Message]) -> None:
        self.stop(reset_messages=True)
        self.events = list(events)
        self._elapsed_before_pause = 0.0
        self._next_index = 0
        self.playback_time_changed.emit(0.0)

    def play(self) -> None:
        if not self.events:
            self.state.status_message.emit("当前没有可播放的剧本")
            return
        if self._is_playing:
            return
        self._start_monotonic = time.monotonic() - self._elapsed_before_pause
        self._is_playing = True
        self.timer.start()
        self.playing_changed.emit(True)
        self.state.status_message.emit("剧本播放开始")

    def pause(self) -> None:
        if not self._is_playing:
            return
        self._elapsed_before_pause = time.monotonic() - self._start_monotonic
        self._is_playing = False
        self.timer.stop()
        self.playing_changed.emit(False)
        self.state.status_message.emit("剧本播放已暂停")

    def stop(self, reset_messages: bool = True) -> None:
        self.timer.stop()
        self._is_playing = False
        self._elapsed_before_pause = 0.0
        self._next_index = 0
        if reset_messages:
            self.state.clear_messages()
        self.playback_time_changed.emit(0.0)
        self.playing_changed.emit(False)

    def _on_tick(self) -> None:
        elapsed = time.monotonic() - self._start_monotonic
        self.playback_time_changed.emit(elapsed)

        while self._next_index < len(self.events):
            event = self.events[self._next_index]
            if (event.timestamp or 0.0) > elapsed:
                break
            self.state.add_message(event)
            self._next_index += 1

        if self._next_index >= len(self.events):
            self.pause()
            self.state.status_message.emit("剧本播放完成")
