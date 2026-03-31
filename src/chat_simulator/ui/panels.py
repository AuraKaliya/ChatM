from __future__ import annotations

from pathlib import Path
from unicodedata import normalize

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QImageReader, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QListView,
    QMessageBox,
    QPushButton,
    QPlainTextEdit,
    QCheckBox,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..exporter import (
    DavinciExportSettings,
    GifExportSettings,
    Mp4ExportSettings,
    PngExportSettings,
    export_davinci_package,
    export_gif,
    export_mp4,
    export_png_sequence,
)
from ..models import Member, Message, RESERVED_MEMBER_IDS, SYSTEM_SENDER_ID
from ..player import ScriptPlayer
from ..resources import emo_path, list_emo_files, store_member_avatar
from ..script_parser import ScriptParseError, load_script_file, save_script_file, validate_script_messages
from ..state import AppState


class MessagePanel(QWidget):
    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        self._pending_selected_row: int | None = None
        self._syncing_timeline = False

        self.sender_combo = QComboBox()
        self.sender_combo.setEditable(True)
        self.sender_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.sender_combo.lineEdit().setPlaceholderText("选择或输入发送者 ID")
        _configure_text_input(self.sender_combo.lineEdit())
        self.message_type_combo = QComboBox()
        self.message_type_combo.addItem("文本", "text")
        self.message_type_combo.addItem("表情包", "sticker")
        self.message_type_combo.currentIndexChanged.connect(self._sync_message_input_mode)
        self.perspective_combo = QComboBox()
        self.perspective_combo.addItems(["self", "other", "system"])
        self.perspective_combo.currentIndexChanged.connect(self._sync_message_input_mode)
        self.content_edit = QPlainTextEdit()
        self.content_edit.setPlaceholderText("输入消息内容")
        self.content_edit.setFixedHeight(120)
        _configure_text_input(self.content_edit)
        self.sticker_combo = QComboBox()
        self.sticker_combo.setEditable(False)
        self.sticker_combo.setView(QListView())
        self.sticker_combo.setMaxVisibleItems(12)
        self.sticker_combo.setIconSize(QSize(48, 48))
        self.sticker_combo.currentIndexChanged.connect(self._update_sticker_preview)
        self.sticker_preview_label = QLabel("未选择表情包")
        self.sticker_preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sticker_preview_label.setFixedSize(160, 160)
        self.sticker_preview_label.setStyleSheet("border: 1px solid #D8D8D8; background: #FAFAFA; color: #666666;")
        self._refresh_stickers()

        add_button = QPushButton("插入消息")
        add_button.clicked.connect(self._add_message)
        update_button = QPushButton("更新选中")
        update_button.clicked.connect(self._update_selected_message)
        delete_button = QPushButton("删除选中")
        delete_button.clicked.connect(self._delete_selected_message)
        move_up_button = QPushButton("上移")
        move_up_button.clicked.connect(lambda: self._move_selected_message(-1))
        move_down_button = QPushButton("下移")
        move_down_button.clicked.connect(lambda: self._move_selected_message(1))
        clear_button = QPushButton("清空消息")
        clear_button.clicked.connect(self.state.clear_messages)

        self.timeline_table = QTableWidget(0, 4)
        self.timeline_table.setHorizontalHeaderLabels(["时间", "发送者", "视角", "内容"])
        self.timeline_table.horizontalHeader().setStretchLastSection(True)
        self.timeline_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.timeline_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.timeline_table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed)
        self.timeline_table.itemSelectionChanged.connect(self._populate_form_from_selection)
        self.timeline_table.itemChanged.connect(self._handle_timeline_item_changed)

        self.script_start_spin = QDoubleSpinBox()
        self.script_start_spin.setRange(0.0, 36000.0)
        self.script_start_spin.setDecimals(2)
        self.script_start_spin.setSingleStep(0.1)
        self.script_start_spin.setValue(0.0)

        self.script_interval_spin = QDoubleSpinBox()
        self.script_interval_spin.setRange(0.1, 3600.0)
        self.script_interval_spin.setDecimals(2)
        self.script_interval_spin.setSingleStep(0.1)
        self.script_interval_spin.setValue(1.2)

        self.script_adaptive_check = QCheckBox("按字数调整节奏")
        self.script_adaptive_check.setChecked(True)

        self.script_export_path_edit = QLineEdit("exports/chat_script.txt")
        _configure_text_input(self.script_export_path_edit)
        script_export_browse_button = QPushButton("选择文件")
        script_export_browse_button.clicked.connect(self._browse_script_export_path)

        generate_timeline_button = QPushButton("生成时间轴")
        generate_timeline_button.clicked.connect(self._generate_timeline)
        export_script_button = QPushButton("导出剧本")
        export_script_button.clicked.connect(self._export_script_from_messages)
        load_to_script_button = QPushButton("载入到剧本面板")
        load_to_script_button.clicked.connect(self._load_messages_into_script_panel)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.addRow("发送者 ID", self.sender_combo)
        form.addRow("消息类型", self.message_type_combo)
        form.addRow("消息视角", self.perspective_combo)
        form.addRow("消息内容", self.content_edit)
        form.addRow("表情包", self.sticker_combo)
        form.addRow("预览", self.sticker_preview_label)
        layout.addLayout(form)

        button_row = QHBoxLayout()
        button_row.addWidget(add_button)
        button_row.addWidget(update_button)
        button_row.addWidget(delete_button)
        button_row.addWidget(move_up_button)
        button_row.addWidget(move_down_button)
        button_row.addWidget(clear_button)
        layout.addLayout(button_row)

        timeline_box = QGroupBox("消息时间线")
        timeline_layout = QVBoxLayout(timeline_box)
        timeline_layout.addWidget(self.timeline_table)
        layout.addWidget(timeline_box, stretch=1)

        script_box = QGroupBox("剧本生成")
        script_layout = QFormLayout(script_box)
        script_layout.addRow("起始时间", self.script_start_spin)
        script_layout.addRow("默认间隔", self.script_interval_spin)
        script_layout.addRow("", self.script_adaptive_check)

        export_path_row = QHBoxLayout()
        export_path_row.addWidget(self.script_export_path_edit)
        export_path_row.addWidget(script_export_browse_button)
        export_path_widget = QWidget()
        export_path_widget.setLayout(export_path_row)
        script_layout.addRow("导出路径", export_path_widget)

        action_row = QHBoxLayout()
        action_row.addWidget(generate_timeline_button)
        action_row.addWidget(export_script_button)
        action_row.addWidget(load_to_script_button)
        action_widget = QWidget()
        action_widget.setLayout(action_row)
        script_layout.addRow(action_widget)

        layout.addWidget(script_box)

        self.state.members_changed.connect(self.refresh_members)
        self.state.messages_changed.connect(self.refresh_messages)
        self.refresh_members()
        self.refresh_messages()
        self._sync_message_input_mode()
        self._update_sticker_preview()

    def refresh_members(self) -> None:
        current = _normalize_text(self.sender_combo.currentText())
        self.sender_combo.clear()
        self.sender_combo.addItems(list(self.state.members.keys()))
        if current:
            index = self.sender_combo.findText(current)
            if index >= 0:
                self.sender_combo.setCurrentIndex(index)
            else:
                self.sender_combo.setEditText(current)

    def refresh_messages(self) -> None:
        self._syncing_timeline = True
        self.timeline_table.setRowCount(len(self.state.messages))
        for row, message in enumerate(self.state.messages):
            items = [
                QTableWidgetItem("" if message.timestamp is None else f"{message.timestamp:.2f}"),
                QTableWidgetItem(message.sender_id),
                QTableWidgetItem(message.perspective),
                QTableWidgetItem(_message_summary(message)),
            ]
            for col, item in enumerate(items):
                item.setData(Qt.ItemDataRole.UserRole, row)
                if col == 0:
                    item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
                else:
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.timeline_table.setItem(row, col, item)

        if self._pending_selected_row is not None:
            row = self._pending_selected_row
            self._pending_selected_row = None
            if 0 <= row < self.timeline_table.rowCount():
                self.timeline_table.selectRow(row)
        self._syncing_timeline = False

    def _build_form_message(self, timestamp: float | None = None) -> Message | None:
        perspective = self.perspective_combo.currentText()
        is_system = perspective == "system"
        sender_id = SYSTEM_SENDER_ID if is_system else _normalize_text(self.sender_combo.currentText())
        message_type = "text" if is_system else self.message_type_combo.currentData()
        content = _normalize_text(self.content_edit.toPlainText())
        sticker_name = "" if is_system else _normalize_text(self.sticker_combo.currentData() or "")

        if not sender_id:
            QMessageBox.warning(self, "Invalid Message", "Please choose a sender ID.")
            return None
        if not is_system and sender_id == SYSTEM_SENDER_ID:
            QMessageBox.warning(self, "Reserved Sender", f"{SYSTEM_SENDER_ID} is reserved for system messages.")
            return None
        if message_type == "text" and not content:
            QMessageBox.warning(self, "Invalid Message", "Please enter message content.")
            return None
        if message_type == "sticker" and not sticker_name:
            QMessageBox.warning(self, "Invalid Message", "Please choose a sticker.")
            return None

        return Message(
            sender_id=sender_id,
            perspective=perspective,  # type: ignore[arg-type]
            content=content if message_type == "text" else sticker_name,
            timestamp=timestamp,
            message_type=message_type,
            sticker_name=sticker_name,
        )

    def _add_message(self) -> None:
        message = self._build_form_message()
        if message is None:
            return

        self._pending_selected_row = len(self.state.messages)
        self.state.add_message(message)
        self.content_edit.clear()

    def _update_selected_message(self) -> None:
        row = self._selected_row()
        if row is None:
            QMessageBox.information(self, "No Message Selected", "Please select a message in the timeline first.")
            return

        message = self._build_form_message(timestamp=self.state.messages[row].timestamp)
        if message is None:
            return

        self._pending_selected_row = row
        self.state.update_message(row, message)
        self.content_edit.clear()

    def _delete_selected_message(self) -> None:
        row = self._selected_row()
        if row is None:
            QMessageBox.information(self, "未选择消息", "请先在时间线中选中一条消息。")
            return

        next_row = row if row < len(self.state.messages) - 1 else row - 1
        self._pending_selected_row = next_row if next_row >= 0 else None
        self.state.remove_message(row)

    def _move_selected_message(self, offset: int) -> None:
        row = self._selected_row()
        if row is None:
            QMessageBox.information(self, "未选择消息", "请先在时间线中选中一条消息。")
            return

        candidate = row + offset
        if candidate < 0 or candidate >= len(self.state.messages):
            return

        self._pending_selected_row = candidate
        self.state.move_message(row, offset)

    def _selected_row(self) -> int | None:
        selected_ranges = self.timeline_table.selectedRanges()
        if not selected_ranges:
            return None
        return selected_ranges[0].topRow()

    def _populate_form_from_selection(self) -> None:
        row = self._selected_row()
        if row is None or row >= len(self.state.messages):
            return

        message = self.state.messages[row]
        self.sender_combo.setCurrentText(message.sender_id)
        self.message_type_combo.setCurrentIndex(self.message_type_combo.findData(message.message_type))
        self.perspective_combo.setCurrentText(message.perspective)
        if message.message_type == "sticker":
            sticker_index = self.sticker_combo.findData(message.sticker_name)
            if sticker_index >= 0:
                self.sticker_combo.setCurrentIndex(sticker_index)
            self.content_edit.clear()
        else:
            self.content_edit.setPlainText(message.content)
        self._sync_message_input_mode()

    def _handle_timeline_item_changed(self, item: QTableWidgetItem) -> None:
        if self._syncing_timeline or item.column() != 0:
            return

        row = item.row()
        if row >= len(self.state.messages):
            return

        raw_value = _normalize_text(item.text())
        if not raw_value:
            self._syncing_timeline = True
            item.setText("")
            self._syncing_timeline = False
            self._update_message_timestamp(row, None)
            return

        try:
            timestamp = float(raw_value)
        except ValueError:
            QMessageBox.warning(self, "时间格式错误", "时间必须是数字，例如 1.20。")
            self._restore_timeline_timestamp(row)
            return

        if timestamp < 0:
            QMessageBox.warning(self, "时间格式错误", "时间不能小于 0。")
            self._restore_timeline_timestamp(row)
            return

        self._update_message_timestamp(row, round(timestamp, 2))

    def _update_message_timestamp(self, row: int, timestamp: float | None) -> None:
        if row >= len(self.state.messages):
            return
        message = self.state.messages[row]
        self._pending_selected_row = row
        self.state.update_message(
            row,
            Message(
                sender_id=message.sender_id,
                perspective=message.perspective,
                content=message.content,
                timestamp=timestamp,
                message_type=message.message_type,
                sticker_name=message.sticker_name,
            ),
        )

    def _restore_timeline_timestamp(self, row: int) -> None:
        if row >= len(self.state.messages):
            return
        message = self.state.messages[row]
        item = self.timeline_table.item(row, 0)
        if item is None:
            return
        self._syncing_timeline = True
        item.setText("" if message.timestamp is None else f"{message.timestamp:.2f}")
        self._syncing_timeline = False

    def _generate_timeline(self) -> None:
        if not self.state.messages:
            QMessageBox.information(self, "没有消息", "请先添加消息再生成时间轴。")
            return

        start_time = self.script_start_spin.value()
        base_interval = self.script_interval_spin.value()
        adaptive = self.script_adaptive_check.isChecked()

        new_messages: list[Message] = []
        current_time = start_time
        for index, message in enumerate(self.state.messages):
            timestamp = round(current_time, 2)
            new_messages.append(
                Message(
                    sender_id=message.sender_id,
                    perspective=message.perspective,
                    content=message.content,
                    timestamp=timestamp,
                    message_type=message.message_type,
                    sticker_name=message.sticker_name,
                )
            )

            if index < len(self.state.messages) - 1:
                current_time += base_interval + self._adaptive_delay(message.content, adaptive)

        self.state.replace_messages(new_messages)
        self.state.status_message.emit("已根据当前消息生成时间轴")

    def _adaptive_delay(self, content: str, enabled: bool) -> float:
        if not enabled:
            return 0.0
        return min(len(content) * 0.06, 1.5)

    def _refresh_stickers(self) -> None:
        current = _normalize_text(self.sticker_combo.currentData() or "")
        self.sticker_combo.clear()
        for sticker_name in list_emo_files():
            icon = _load_sticker_icon(sticker_name, 48)
            self.sticker_combo.addItem(icon, sticker_name, sticker_name)
        if current:
            index = self.sticker_combo.findData(current)
            if index >= 0:
                self.sticker_combo.setCurrentIndex(index)
        self._update_sticker_preview()

    def _sync_message_input_mode(self) -> None:
        is_system = self.perspective_combo.currentText() == "system"
        if is_system:
            self.sender_combo.setCurrentText(SYSTEM_SENDER_ID)
            self.sender_combo.setEnabled(False)
            self.message_type_combo.setCurrentIndex(self.message_type_combo.findData("text"))
            self.message_type_combo.setEnabled(False)
        else:
            self.sender_combo.setEnabled(True)
            self.message_type_combo.setEnabled(True)

        message_type = self.message_type_combo.currentData()
        is_text = message_type == "text"
        self.content_edit.setEnabled(True)
        self.sticker_combo.setEnabled((not is_text) and (not is_system))
        self.sticker_preview_label.setEnabled((not is_text) and (not is_system))
        if is_system:
            self.content_edit.setPlaceholderText("Enter system message content")
        elif is_text:
            self.content_edit.setPlaceholderText("Enter message content")
        else:
            self.content_edit.setPlaceholderText("Sticker messages do not use text content")
        self._update_sticker_preview()

    def _update_sticker_preview(self) -> None:
        message_type = self.message_type_combo.currentData()
        sticker_name = _normalize_text(self.sticker_combo.currentData() or "")
        if message_type != "sticker":
            self.sticker_preview_label.setPixmap(QPixmap())
            self.sticker_preview_label.setText("文本消息无表情预览")
            return
        if not sticker_name:
            self.sticker_preview_label.setPixmap(QPixmap())
            self.sticker_preview_label.setText("未选择表情包")
            return

        pixmap = _load_sticker_pixmap(sticker_name, 144)
        if pixmap.isNull():
            self.sticker_preview_label.setPixmap(QPixmap())
            self.sticker_preview_label.setText("预览加载失败")
            return

        preview = pixmap.scaled(
            self.sticker_preview_label.width() - 12,
            self.sticker_preview_label.height() - 12,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.sticker_preview_label.setText("")
        self.sticker_preview_label.setPixmap(preview)

    def _browse_script_export_path(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "导出剧本文件",
            self.script_export_path_edit.text().strip() or "exports/chat_script.txt",
            "Text Files (*.txt);;All Files (*)",
        )
        if path:
            self.script_export_path_edit.setText(_normalize_text(path))

    def _validated_script_messages(self) -> list[Message] | None:
        messages = list(self.state.messages)
        if not messages:
            QMessageBox.information(self, "没有消息", "请先添加消息。")
            return None
        try:
            validate_script_messages(messages)
        except ScriptParseError as exc:
            QMessageBox.warning(self, "剧本不可导出", str(exc))
            return None
        return messages

    def _export_script_from_messages(self) -> None:
        messages = self._validated_script_messages()
        if messages is None:
            return

        path = _normalize_text(self.script_export_path_edit.text()) or "exports/chat_script.txt"
        try:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            save_script_file(path, messages, precision=2)
        except OSError as exc:
            QMessageBox.critical(self, "导出失败", f"无法写入剧本文件:\n{exc}")
            return

        self.state.status_message.emit(f"剧本已导出: {path}")
        QMessageBox.information(self, "导出完成", f"剧本已导出到:\n{Path(path).resolve()}")

    def _load_messages_into_script_panel(self) -> None:
        messages = self._validated_script_messages()
        if messages is None:
            return

        script_path = _normalize_text(self.script_export_path_edit.text())
        self.state.set_script_events(messages, script_path=script_path)
        self.state.status_message.emit("当前消息已载入剧本面板")


class StylePanel(QWidget):
    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state

        self.background_combo = QComboBox()
        self.background_combo.addItems(["white", "transparent"])

        self.self_bubble_edit = QLineEdit(state.style.self_bubble_color)
        self.other_bubble_edit = QLineEdit(state.style.other_bubble_color)
        self.self_text_edit = QLineEdit(state.style.self_text_color)
        self.other_text_edit = QLineEdit(state.style.other_text_color)

        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(10, 64)
        self.font_size_spin.setValue(state.style.font_size)

        self.avatar_size_spin = QSpinBox()
        self.avatar_size_spin.setRange(24, 128)
        self.avatar_size_spin.setValue(state.style.avatar_size)

        self.radius_spin = QSpinBox()
        self.radius_spin.setRange(0, 48)
        self.radius_spin.setValue(state.style.bubble_radius)

        self.canvas_width_spin = QSpinBox()
        self.canvas_width_spin.setRange(320, 4096)
        self.canvas_width_spin.setValue(state.style.canvas_width)

        self.canvas_height_spin = QSpinBox()
        self.canvas_height_spin.setRange(320, 4096)
        self.canvas_height_spin.setValue(state.style.canvas_height)

        self.hide_delay_spin = QDoubleSpinBox()
        self.hide_delay_spin.setRange(0.0, 10.0)
        self.hide_delay_spin.setSingleStep(0.1)
        self.hide_delay_spin.setValue(state.style.idle_hide_delay)

        self.fade_in_spin = QDoubleSpinBox()
        self.fade_in_spin.setRange(0.0, 5.0)
        self.fade_in_spin.setSingleStep(0.05)
        self.fade_in_spin.setValue(state.style.fade_in_duration)

        self.fade_out_spin = QDoubleSpinBox()
        self.fade_out_spin.setRange(0.0, 5.0)
        self.fade_out_spin.setSingleStep(0.05)
        self.fade_out_spin.setValue(state.style.fade_out_duration)

        apply_button = QPushButton("应用样式")
        apply_button.clicked.connect(self._apply_style)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.addRow("背景模式", self.background_combo)
        form.addRow("自己气泡色", self.self_bubble_edit)
        form.addRow("他人气泡色", self.other_bubble_edit)
        form.addRow("自己文字色", self.self_text_edit)
        form.addRow("他人文字色", self.other_text_edit)
        form.addRow("字体大小", self.font_size_spin)
        form.addRow("头像尺寸", self.avatar_size_spin)
        form.addRow("圆角半径", self.radius_spin)
        form.addRow("画布宽度", self.canvas_width_spin)
        form.addRow("画布高度", self.canvas_height_spin)
        form.addRow("隐藏延迟", self.hide_delay_spin)
        form.addRow("淡入时长", self.fade_in_spin)
        form.addRow("淡出时长", self.fade_out_spin)
        layout.addLayout(form)
        layout.addWidget(apply_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addStretch(1)

        self.state.style_changed.connect(self.refresh_from_state)
        self.refresh_from_state()

    def refresh_from_state(self) -> None:
        style = self.state.style
        self.background_combo.setCurrentText(style.background_mode)
        self.self_bubble_edit.setText(style.self_bubble_color)
        self.other_bubble_edit.setText(style.other_bubble_color)
        self.self_text_edit.setText(style.self_text_color)
        self.other_text_edit.setText(style.other_text_color)
        self.font_size_spin.setValue(style.font_size)
        self.avatar_size_spin.setValue(style.avatar_size)
        self.radius_spin.setValue(style.bubble_radius)
        self.canvas_width_spin.setValue(style.canvas_width)
        self.canvas_height_spin.setValue(style.canvas_height)
        self.hide_delay_spin.setValue(style.idle_hide_delay)
        self.fade_in_spin.setValue(style.fade_in_duration)
        self.fade_out_spin.setValue(style.fade_out_duration)

    def _apply_style(self) -> None:
        self.state.update_style(
            background_mode=self.background_combo.currentText(),
            self_bubble_color=self.self_bubble_edit.text().strip() or "#95EC69",
            other_bubble_color=self.other_bubble_edit.text().strip() or "#FFFFFF",
            self_text_color=self.self_text_edit.text().strip() or "#000000",
            other_text_color=self.other_text_edit.text().strip() or "#000000",
            font_size=self.font_size_spin.value(),
            avatar_size=self.avatar_size_spin.value(),
            bubble_radius=self.radius_spin.value(),
            canvas_width=self.canvas_width_spin.value(),
            canvas_height=self.canvas_height_spin.value(),
            idle_hide_delay=self.hide_delay_spin.value(),
            fade_in_duration=self.fade_in_spin.value(),
            fade_out_duration=self.fade_out_spin.value(),
        )


class MemberPanel(QWidget):
    def __init__(self, state: AppState, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state

        self.member_list = QListWidget()
        self.member_list.currentItemChanged.connect(self._populate_form)

        self.member_id_edit = QLineEdit()
        self.member_id_edit.setPlaceholderText("支持中文成员 ID")
        _configure_text_input(self.member_id_edit)
        self.avatar_path_edit = QLineEdit()
        self.avatar_path_edit.setPlaceholderText("支持中文头像路径")
        _configure_text_input(self.avatar_path_edit)
        browse_button = QPushButton("浏览头像")
        browse_button.clicked.connect(self._browse_avatar)

        save_button = QPushButton("保存成员")
        save_button.clicked.connect(self._save_member)
        delete_button = QPushButton("删除成员")
        delete_button.clicked.connect(self._delete_member)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("成员预设"))
        layout.addWidget(self.member_list)

        form = QFormLayout()
        form.addRow("成员 ID", self.member_id_edit)

        avatar_row = QHBoxLayout()
        avatar_row.addWidget(self.avatar_path_edit)
        avatar_row.addWidget(browse_button)
        avatar_widget = QWidget()
        avatar_widget.setLayout(avatar_row)
        form.addRow("头像路径", avatar_widget)
        layout.addLayout(form)

        button_row = QHBoxLayout()
        button_row.addWidget(save_button)
        button_row.addWidget(delete_button)
        layout.addLayout(button_row)

        self.state.members_changed.connect(self.refresh_members)
        self.refresh_members()

    def refresh_members(self) -> None:
        current_id = _normalize_text(self.member_id_edit.text())
        self.member_list.clear()
        for member in self.state.members.values():
            label = member.member_id if not member.avatar_path else f"{member.member_id}  [{Path(member.avatar_path).name}]"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, member.member_id)
            self.member_list.addItem(item)

        if current_id:
            for row in range(self.member_list.count()):
                item = self.member_list.item(row)
                if item.data(Qt.ItemDataRole.UserRole) == current_id:
                    self.member_list.setCurrentItem(item)
                    break

    def _populate_form(self, current: QListWidgetItem | None, previous: QListWidgetItem | None) -> None:
        del previous
        if current is None:
            return
        member_id = current.data(Qt.ItemDataRole.UserRole)
        member = self.state.members.get(member_id)
        if member is None:
            return
        self.member_id_edit.setText(member.member_id)
        self.avatar_path_edit.setText(member.avatar_path)

    def _browse_avatar(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择头像",
            "",
            "Images (*.png *.jpg *.jpeg *.bmp *.webp)",
        )
        if path:
            self.avatar_path_edit.setText(_normalize_text(path))

    def _save_member(self) -> None:
        member_id = _normalize_text(self.member_id_edit.text())
        if not member_id:
            QMessageBox.warning(self, "信息不完整", "成员 ID 不能为空。")
            return
        if member_id in RESERVED_MEMBER_IDS:
            QMessageBox.warning(self, "Reserved ID", f"{member_id} is reserved.")
            return

        avatar_path = _normalize_text(self.avatar_path_edit.text())
        if avatar_path:
            try:
                avatar_path = store_member_avatar(avatar_path, member_id)
            except (OSError, ValueError) as exc:
                QMessageBox.critical(self, "Save Member Failed", str(exc))
                return

        self.state.upsert_member(
            Member(
                member_id=member_id,
                avatar_path=avatar_path,
            )
        )
        self.avatar_path_edit.setText(avatar_path)

    def _delete_member(self) -> None:
        member_id = _normalize_text(self.member_id_edit.text())
        if not member_id:
            return
        self.state.remove_member(member_id)
        self.member_id_edit.clear()
        self.avatar_path_edit.clear()


class ScriptPanel(QWidget):
    def __init__(self, state: AppState, player: ScriptPlayer, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        self.player = player

        self.path_edit = QLineEdit()
        _configure_text_input(self.path_edit)
        browse_button = QPushButton("浏览")
        browse_button.clicked.connect(self._browse_script)
        load_button = QPushButton("载入剧本")
        load_button.clicked.connect(self._load_script)
        play_button = QPushButton("播放")
        play_button.clicked.connect(self._play_script)
        stop_button = QPushButton("停止")
        stop_button.clicked.connect(self.player.stop)
        to_messages_button = QPushButton("载入到消息区")
        to_messages_button.clicked.connect(self._load_script_into_messages)

        self.export_dir_edit = QLineEdit("exports/png_sequence")
        _configure_text_input(self.export_dir_edit)
        export_browse_button = QPushButton("选择目录")
        export_browse_button.clicked.connect(self._browse_export_dir)
        self.export_prefix_edit = QLineEdit("frame")
        _configure_text_input(self.export_prefix_edit)
        self.export_fps_spin = QSpinBox()
        self.export_fps_spin.setRange(1, 120)
        self.export_fps_spin.setValue(30)
        self.export_tail_spin = QDoubleSpinBox()
        self.export_tail_spin.setRange(0.0, 10.0)
        self.export_tail_spin.setSingleStep(0.1)
        self.export_tail_spin.setValue(1.0)
        export_button = QPushButton("导出 PNG 序列")
        export_button.clicked.connect(self._export_png_sequence)

        self.mp4_path_edit = QLineEdit("exports/chat_simulator.mp4")
        _configure_text_input(self.mp4_path_edit)
        mp4_browse_button = QPushButton("选择文件")
        mp4_browse_button.clicked.connect(self._browse_mp4_path)
        self.ffmpeg_path_edit = QLineEdit("ffmpeg")
        _configure_text_input(self.ffmpeg_path_edit)
        ffmpeg_browse_button = QPushButton("选择 ffmpeg")
        ffmpeg_browse_button.clicked.connect(self._browse_ffmpeg_path)
        self.mp4_crf_spin = QSpinBox()
        self.mp4_crf_spin.setRange(0, 51)
        self.mp4_crf_spin.setValue(18)
        export_mp4_button = QPushButton("导出 MP4")
        export_mp4_button.clicked.connect(self._export_mp4)

        self.gif_path_edit = QLineEdit("exports/chat_simulator.gif")
        _configure_text_input(self.gif_path_edit)
        gif_browse_button = QPushButton("选择文件")
        gif_browse_button.clicked.connect(self._browse_gif_path)
        self.gif_fps_spin = QSpinBox()
        self.gif_fps_spin.setRange(1, 50)
        self.gif_fps_spin.setValue(15)
        self.gif_loop_spin = QSpinBox()
        self.gif_loop_spin.setRange(0, 9999)
        self.gif_loop_spin.setValue(0)
        self.gif_loop_spin.setSpecialValueText("无限循环")
        export_gif_button = QPushButton("导出 GIF")
        export_gif_button.clicked.connect(self._export_gif)

        self.davinci_root_edit = QLineEdit("exports/davinci")
        _configure_text_input(self.davinci_root_edit)
        davinci_root_browse_button = QPushButton("选择目录")
        davinci_root_browse_button.clicked.connect(self._browse_davinci_root)
        self.davinci_clip_name_edit = QLineEdit("shot_001")
        _configure_text_input(self.davinci_clip_name_edit)
        export_davinci_button = QPushButton("导出 DaVinci 透明素材")
        export_davinci_button.clicked.connect(self._export_davinci_package)

        self.time_adjust_spin = QDoubleSpinBox()
        self.time_adjust_spin.setRange(-36000.0, 36000.0)
        self.time_adjust_spin.setDecimals(2)
        self.time_adjust_spin.setSingleStep(0.1)
        self.time_adjust_spin.setValue(0.0)
        adjust_time_button = QPushButton("应用到选中及后续")
        adjust_time_button.clicked.connect(self._adjust_selected_timestamps)

        self.script_table = QTableWidget(0, 4)
        self.script_table.setHorizontalHeaderLabels(["时间", "发送者", "视角", "内容"])
        self.script_table.horizontalHeader().setStretchLastSection(True)
        self.script_table.setMinimumHeight(_table_minimum_height(self.script_table, 10))
        self.script_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.script_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)

        layout = QVBoxLayout(self)

        file_box = QGroupBox("剧本文件")
        file_layout = QVBoxLayout(file_box)
        path_row = QHBoxLayout()
        path_row.addWidget(self.path_edit)
        path_row.addWidget(browse_button)
        file_layout.addLayout(path_row)

        control_row = QHBoxLayout()
        control_row.addWidget(load_button)
        control_row.addWidget(play_button)
        control_row.addWidget(stop_button)
        control_row.addWidget(to_messages_button)
        file_layout.addLayout(control_row)

        time_box = QGroupBox("时间调整")
        time_layout = QFormLayout(time_box)
        time_layout.addRow("时间增量（秒）", self.time_adjust_spin)
        time_layout.addRow(QLabel("说明：减少时不能早于上一条消息，应用后会保持后续间隔不变。"))
        time_layout.addRow(adjust_time_button)

        export_box = QGroupBox("导出")
        export_layout = QFormLayout(export_box)
        export_dir_row = QHBoxLayout()
        export_dir_row.addWidget(self.export_dir_edit)
        export_dir_row.addWidget(export_browse_button)
        export_dir_widget = QWidget()
        export_dir_widget.setLayout(export_dir_row)
        export_layout.addRow("输出目录", export_dir_widget)
        export_layout.addRow("文件前缀", self.export_prefix_edit)
        export_layout.addRow("帧率 FPS", self.export_fps_spin)
        export_layout.addRow("尾部留白", self.export_tail_spin)
        export_layout.addRow(export_button)

        mp4_path_row = QHBoxLayout()
        mp4_path_row.addWidget(self.mp4_path_edit)
        mp4_path_row.addWidget(mp4_browse_button)
        mp4_path_widget = QWidget()
        mp4_path_widget.setLayout(mp4_path_row)

        ffmpeg_row = QHBoxLayout()
        ffmpeg_row.addWidget(self.ffmpeg_path_edit)
        ffmpeg_row.addWidget(ffmpeg_browse_button)
        ffmpeg_widget = QWidget()
        ffmpeg_widget.setLayout(ffmpeg_row)

        export_layout.addRow(QLabel(""))
        export_layout.addRow("MP4 输出", mp4_path_widget)
        export_layout.addRow("ffmpeg 路径", ffmpeg_widget)
        export_layout.addRow("视频质量 CRF", self.mp4_crf_spin)
        export_layout.addRow(export_mp4_button)

        gif_path_row = QHBoxLayout()
        gif_path_row.addWidget(self.gif_path_edit)
        gif_path_row.addWidget(gif_browse_button)
        gif_path_widget = QWidget()
        gif_path_widget.setLayout(gif_path_row)

        export_layout.addRow(QLabel(""))
        export_layout.addRow("GIF 输出", gif_path_widget)
        export_layout.addRow("GIF 帧率", self.gif_fps_spin)
        export_layout.addRow("GIF 循环", self.gif_loop_spin)
        export_layout.addRow(export_gif_button)

        davinci_root_row = QHBoxLayout()
        davinci_root_row.addWidget(self.davinci_root_edit)
        davinci_root_row.addWidget(davinci_root_browse_button)
        davinci_root_widget = QWidget()
        davinci_root_widget.setLayout(davinci_root_row)

        export_layout.addRow(QLabel(""))
        export_layout.addRow("DaVinci 根目录", davinci_root_widget)
        export_layout.addRow("素材名", self.davinci_clip_name_edit)
        export_layout.addRow(export_davinci_button)

        layout.addWidget(file_box)
        layout.addWidget(time_box)
        layout.addWidget(export_box)
        layout.addWidget(self.script_table)

        self.state.script_changed.connect(self.refresh_from_state)
        self.refresh_from_state()

    def _browse_script(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择剧本文件",
            "",
            "Text Files (*.txt *.md *.csv);;All Files (*)",
        )
        if path:
            self.path_edit.setText(_normalize_text(path))

    def _load_script(self) -> None:
        path = _normalize_text(self.path_edit.text())
        if not path:
            QMessageBox.warning(self, "缺少路径", "请先选择剧本文件。")
            return

        try:
            events = load_script_file(path)
        except (OSError, ScriptParseError) as exc:
            QMessageBox.critical(self, "剧本载入失败", str(exc))
            return

        self.state.set_script_events(events, script_path=path)
        self.player.load_events(events)
        self._fill_table(events)

    def _fill_table(self, events: list[Message]) -> None:
        self.script_table.setRowCount(len(events))
        for row, event in enumerate(events):
            timestamp = f"{event.timestamp:.2f}" if event.timestamp is not None else ""
            items = [
                QTableWidgetItem(timestamp),
                QTableWidgetItem(event.sender_id),
                QTableWidgetItem(event.perspective),
                QTableWidgetItem(_message_summary(event)),
            ]
            for col, item in enumerate(items):
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.script_table.setItem(row, col, item)

    def _selected_script_row(self) -> int | None:
        selected_ranges = self.script_table.selectedRanges()
        if not selected_ranges:
            return None
        return selected_ranges[0].topRow()

    def _play_script(self) -> None:
        if not self.state.script_events:
            self._load_script()
        if self.state.script_events:
            self.player.load_events(self.state.script_events)
            self.player.play()

    def _load_script_into_messages(self) -> None:
        if not self.state.script_events:
            self._load_script()
        if not self.state.script_events:
            QMessageBox.warning(self, "缺少剧本", "请先载入剧本后再转成消息。")
            return

        self.player.stop(reset_messages=False)
        self.state.replace_messages([_clone_message(event) for event in self.state.script_events])
        self.state.status_message.emit(f"已将剧本转为当前消息，共 {len(self.state.script_events)} 条")

    def _adjust_selected_timestamps(self) -> None:
        row = self._selected_script_row()
        if row is None:
            QMessageBox.information(self, "未选择消息", "请先在剧本列表中选中一条消息。")
            return

        if row >= len(self.state.script_events):
            return

        event = self.state.script_events[row]
        if event.timestamp is None:
            QMessageBox.warning(self, "时间不可调整", "当前选中消息没有时间点，无法调整。")
            return

        delta = round(self.time_adjust_spin.value(), 2)
        if delta == 0:
            return

        minimum_timestamp = 0.0
        if row > 0:
            previous_timestamp = self.state.script_events[row - 1].timestamp
            if previous_timestamp is not None:
                minimum_timestamp = previous_timestamp

        if event.timestamp + delta < minimum_timestamp:
            QMessageBox.warning(
                self,
                "调整失败",
                f"减少后的时间不能早于上一条消息。\n当前最早可调整到 {minimum_timestamp:.2f}s。",
            )
            return

        if not self.state.shift_script_events_from(row, delta):
            QMessageBox.warning(self, "调整失败", "剧本时间调整没有成功，请检查当前选中行。")
            return

        self.script_table.selectRow(row)
        self.player.load_events(self.state.script_events)

    def refresh_from_state(self) -> None:
        self.path_edit.setText(self.state.script_path)
        self._fill_table(self.state.script_events)

    def _browse_export_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self,
            "选择导出目录",
            self.export_dir_edit.text().strip() or "",
        )
        if path:
            self.export_dir_edit.setText(_normalize_text(path))

    def _browse_mp4_path(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "选择 MP4 输出文件",
            self.mp4_path_edit.text().strip() or "exports/chat_simulator.mp4",
            "MP4 Video (*.mp4);;All Files (*)",
        )
        if path:
            self.mp4_path_edit.setText(_normalize_text(path))

    def _browse_ffmpeg_path(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "选择 ffmpeg 可执行文件",
            self.ffmpeg_path_edit.text().strip() or "",
            "Executable (*.exe *.bat);;All Files (*)",
        )
        if path:
            self.ffmpeg_path_edit.setText(_normalize_text(path))

    def _browse_gif_path(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self,
            "选择 GIF 输出文件",
            self.gif_path_edit.text().strip() or "exports/chat_simulator.gif",
            "GIF Image (*.gif);;All Files (*)",
        )
        if path:
            self.gif_path_edit.setText(_normalize_text(path))

    def _browse_davinci_root(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self,
            "选择 DaVinci 素材输出根目录",
            self.davinci_root_edit.text().strip() or "",
        )
        if path:
            self.davinci_root_edit.setText(_normalize_text(path))

    def _export_png_sequence(self) -> None:
        if not self.state.script_events:
            self._load_script()
        if not self.state.script_events:
            QMessageBox.warning(self, "缺少剧本", "请先载入剧本后再导出。")
            return

        output_dir = _normalize_text(self.export_dir_edit.text()) or "exports/png_sequence"
        file_prefix = _normalize_text(self.export_prefix_edit.text()) or "frame"

        settings = PngExportSettings(
            output_dir=output_dir,
            fps=self.export_fps_spin.value(),
            tail_padding=self.export_tail_spin.value(),
            file_prefix=file_prefix,
        )

        self.player.stop(reset_messages=False)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            frame_count = export_png_sequence(
                members=self.state.members,
                events=self.state.script_events,
                style=self.state.style,
                settings=settings,
                progress_callback=self._report_export_progress,
            )
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        finally:
            QApplication.restoreOverrideCursor()

        QMessageBox.information(
            self,
            "导出完成",
            f"已导出 {frame_count} 帧到:\n{Path(output_dir).resolve()}",
        )

    def _report_export_progress(self, current: int, total: int) -> None:
        self.state.status_message.emit(f"正在导出 PNG 序列: {current}/{total}")

    def _export_mp4(self) -> None:
        if not self.state.script_events:
            self._load_script()
        if not self.state.script_events:
            QMessageBox.warning(self, "缺少剧本", "请先载入剧本后再导出。")
            return

        output_path = _normalize_text(self.mp4_path_edit.text()) or "exports/chat_simulator.mp4"
        settings = Mp4ExportSettings(
            output_path=output_path,
            ffmpeg_path=_normalize_text(self.ffmpeg_path_edit.text()) or "ffmpeg",
            fps=self.export_fps_spin.value(),
            tail_padding=self.export_tail_spin.value(),
            file_prefix=_normalize_text(self.export_prefix_edit.text()) or "frame",
            crf=self.mp4_crf_spin.value(),
        )

        self.player.stop(reset_messages=False)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            output_file = export_mp4(
                members=self.state.members,
                events=self.state.script_events,
                style=self.state.style,
                settings=settings,
                progress_callback=self._report_mp4_progress,
            )
        except (OSError, ValueError, FileNotFoundError) as exc:
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        finally:
            QApplication.restoreOverrideCursor()

        note = ""
        if self.state.style.background_mode == "transparent":
            note = "\n\n当前样式为透明背景，MP4 已自动以白底合成。若需要透明素材，请导出 PNG 序列。"
        QMessageBox.information(
            self,
            "导出完成",
            f"MP4 已导出到:\n{output_file}{note}",
        )

    def _report_mp4_progress(self, current: int, total: int) -> None:
        self.state.status_message.emit(f"正在导出 MP4 帧: {current}/{total}")

    def _export_gif(self) -> None:
        if not self.state.script_events:
            self._load_script()
        if not self.state.script_events:
            QMessageBox.warning(self, "缺少剧本", "请先载入剧本后再导出。")
            return

        output_path = _normalize_text(self.gif_path_edit.text()) or "exports/chat_simulator.gif"
        settings = GifExportSettings(
            output_path=output_path,
            fps=self.gif_fps_spin.value(),
            tail_padding=self.export_tail_spin.value(),
            loop=self.gif_loop_spin.value(),
        )

        self.player.stop(reset_messages=False)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            output_file = export_gif(
                members=self.state.members,
                events=self.state.script_events,
                style=self.state.style,
                settings=settings,
                progress_callback=self._report_gif_progress,
            )
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        finally:
            QApplication.restoreOverrideCursor()

        note = ""
        if self.state.style.background_mode == "transparent":
            note = "\n\n当前样式为透明背景，GIF 已自动以白底合成。若需要透明素材，请导出 PNG 序列。"
        QMessageBox.information(
            self,
            "导出完成",
            f"GIF 已导出到:\n{output_file}{note}",
        )

    def _report_gif_progress(self, current: int, total: int) -> None:
        self.state.status_message.emit(f"正在导出 GIF 帧: {current}/{total}")

    def _export_davinci_package(self) -> None:
        if not self.state.script_events:
            self._load_script()
        if not self.state.script_events:
            QMessageBox.warning(self, "缺少剧本", "请先载入剧本后再导出。")
            return

        settings = DavinciExportSettings(
            output_root_dir=_normalize_text(self.davinci_root_edit.text()) or "exports/davinci",
            clip_name=_normalize_text(self.davinci_clip_name_edit.text()) or "shot_001",
            fps=self.export_fps_spin.value(),
            tail_padding=self.export_tail_spin.value(),
        )

        self.player.stop(reset_messages=False)
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            package_dir = export_davinci_package(
                members=self.state.members,
                events=self.state.script_events,
                style=self.state.style,
                settings=settings,
                progress_callback=self._report_davinci_progress,
            )
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "导出失败", str(exc))
            return
        finally:
            QApplication.restoreOverrideCursor()

        QMessageBox.information(
            self,
            "导出完成",
            f"DaVinci 透明素材已导出到:\n{package_dir}\n\n包含:\n- 透明 PNG 序列\n- export_info.json",
        )

    def _report_davinci_progress(self, current: int, total: int) -> None:
        self.state.status_message.emit(f"正在导出 DaVinci 透明素材: {current}/{total}")


def _normalize_text(value: str) -> str:
    return normalize("NFC", value).strip()


def _configure_text_input(widget: QWidget) -> None:
    widget.setAttribute(Qt.WidgetAttribute.WA_InputMethodEnabled, True)


def _message_summary(message: Message) -> str:
    if message.message_type == "sticker":
        return f"[表情] {message.sticker_name}"
    return message.content


def _clone_message(message: Message) -> Message:
    return Message(
        sender_id=message.sender_id,
        perspective=message.perspective,
        content=message.content,
        timestamp=message.timestamp,
        message_type=message.message_type,
        sticker_name=message.sticker_name,
    )


def _load_sticker_icon(sticker_name: str, target_size: int) -> QIcon:
    pixmap = _load_sticker_pixmap(sticker_name, target_size)
    return QIcon(pixmap) if not pixmap.isNull() else QIcon()


def _load_sticker_pixmap(sticker_name: str, target_size: int) -> QPixmap:
    try:
        path = emo_path(sticker_name)
    except ValueError:
        return QPixmap()

    reader = QImageReader(str(path))
    image = reader.read()
    if image.isNull():
        return QPixmap()

    pixmap = QPixmap.fromImage(image)
    return pixmap.scaled(
        target_size,
        target_size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )


def _table_minimum_height(table: QTableWidget, visible_rows: int) -> int:
    header_height = table.horizontalHeader().sizeHint().height()
    row_height = table.verticalHeader().defaultSectionSize()
    frame = table.frameWidth() * 2
    extra = 4
    return header_height + (row_height * visible_rows) + frame + extra
