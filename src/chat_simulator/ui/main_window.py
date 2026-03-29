from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QFileDialog,
    QFrame,
    QLabel,
    QMainWindow,
    QMessageBox,
    QScrollArea,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..player import ScriptPlayer
from ..state import AppState
from ..storage import ProjectStorageError, load_project, save_project
from .panels import MemberPanel, MessagePanel, ScriptPanel, StylePanel
from .preview import ChatPreviewWidget


class MainWindow(QMainWindow):
    def __init__(self, state: AppState, player: ScriptPlayer) -> None:
        super().__init__()
        self.state = state
        self.player = player
        self.current_project_path = ""

        self.setWindowTitle("Chat Simulator")
        self.resize(1280, 860)

        central = QWidget()
        self.setCentralWidget(central)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        preview_container = QWidget()
        preview_layout = QVBoxLayout(preview_container)
        preview_layout.setContentsMargins(16, 16, 16, 16)
        preview_layout.setSpacing(12)

        preview_title = QLabel("聊天预览")
        preview_title.setStyleSheet("font-size: 18px; font-weight: 600;")
        preview_layout.addWidget(preview_title)

        preview_widget = ChatPreviewWidget(state)
        preview_layout.addWidget(preview_widget, stretch=1)

        controls = QTabWidget()
        controls.setUsesScrollButtons(True)
        controls.addTab(MessagePanel(state), "消息")
        controls.addTab(StylePanel(state), "样式")
        controls.addTab(MemberPanel(state), "成员")
        controls.addTab(self._wrap_scroll_panel(ScriptPanel(state, player)), "剧本")

        splitter.addWidget(preview_container)
        splitter.addWidget(controls)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(splitter)

        status_bar = self.statusBar()
        status_bar.showMessage("就绪")
        self.state.status_message.connect(status_bar.showMessage)

        self._create_file_menu()
        self._update_window_title()

    def _create_file_menu(self) -> None:
        file_menu = self.menuBar().addMenu("文件")

        new_action = QAction("新建项目", self)
        new_action.triggered.connect(self._new_project)
        file_menu.addAction(new_action)

        open_action = QAction("打开项目...", self)
        open_action.triggered.connect(self._open_project)
        file_menu.addAction(open_action)

        save_action = QAction("保存项目", self)
        save_action.triggered.connect(self._save_project)
        file_menu.addAction(save_action)

        save_as_action = QAction("项目另存为...", self)
        save_as_action.triggered.connect(self._save_project_as)
        file_menu.addAction(save_as_action)

    def _new_project(self) -> None:
        self.player.stop(reset_messages=False)
        self.state.reset_project()
        self.current_project_path = ""
        self._update_window_title()

    def _open_project(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "打开项目",
            self.current_project_path,
            "Chat Simulator Project (*.json);;All Files (*)",
        )
        if not path:
            return

        try:
            project = load_project(path)
        except ProjectStorageError as exc:
            QMessageBox.critical(self, "打开项目失败", str(exc))
            return

        self.player.stop(reset_messages=False)
        self.state.load_project(project)
        self.current_project_path = path
        self._update_window_title()

    def _save_project(self) -> None:
        if not self.current_project_path:
            self._save_project_as()
            return
        self._save_to_path(self.current_project_path)

    def _save_project_as(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "项目另存为",
            self.current_project_path or "chat-project.json",
            "Chat Simulator Project (*.json);;All Files (*)",
        )
        if not path:
            return
        self._save_to_path(path)

    def _save_to_path(self, path: str) -> None:
        try:
            save_project(path, self.state.project)
        except OSError as exc:
            QMessageBox.critical(self, "保存项目失败", f"无法写入文件:\n{exc}")
            return

        self.current_project_path = path
        self._update_window_title()
        self.state.status_message.emit(f"项目已保存: {path}")

    def _update_window_title(self) -> None:
        project_name = self.current_project_path or "未保存项目"
        self.setWindowTitle(f"Chat Simulator - {project_name}")

    def _wrap_scroll_panel(self, panel: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidget(panel)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setSizeAdjustPolicy(QAbstractScrollArea.SizeAdjustPolicy.AdjustToContents)
        return scroll
