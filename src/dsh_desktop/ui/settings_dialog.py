"""Native settings dialog: form fields for the app config, save writes back."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
)

from ..config import CONFIG_PATH, Config, is_valid_dsh_repo


class SettingsDialog(QDialog):
    """Edit the app config via form fields; Save writes back to config.json."""

    def __init__(self, config: Config, parent=None) -> None:
        super().__init__(parent)
        self._config = config
        self.setWindowTitle("设置")
        self.setMinimumWidth(480)
        self._build_ui()
        self._load_values()

    def _build_ui(self) -> None:
        layout = QHBoxLayout(self)
        form = QFormLayout()

        # repo_dir (with directory picker)
        self._repo_dir_edit = QLineEdit()
        repo_btn = QPushButton("浏览…")
        repo_btn.clicked.connect(self._pick_repo_dir)
        repo_row = QHBoxLayout()
        repo_row.addWidget(self._repo_dir_edit)
        repo_row.addWidget(repo_btn)
        form.addRow("DSH 目录", repo_row)
        self._repo_dir_hint = QLabel("")
        self._repo_dir_hint.setStyleSheet("color: #888; font-size: 12px;")
        form.addRow("", self._repo_dir_hint)

        # port
        self._port_spin = QSpinBox()
        self._port_spin.setRange(0, 65535)
        self._port_spin.setSpecialValueText("随机端口")
        form.addRow("端口", self._port_spin)

        # zoom
        self._zoom_spin = QDoubleSpinBox()
        self._zoom_spin.setRange(0.5, 2.0)
        self._zoom_spin.setSingleStep(0.1)
        self._zoom_spin.setDecimals(1)
        self._zoom_spin.setSuffix("x")
        form.addRow("缩放", self._zoom_spin)

        # global_shortcut
        self._shortcut_edit = QLineEdit()
        self._shortcut_edit.setPlaceholderText("如 Ctrl+Shift+D（空=禁用）")
        form.addRow("全局快捷键", self._shortcut_edit)

        # editor
        self._editor_edit = QLineEdit()
        self._editor_edit.setPlaceholderText("如 emacs / code / vim（空=系统默认）")
        form.addRow("编辑器", self._editor_edit)

        # checkboxes
        self._disable_gpu_cb = QCheckBox("强制 CPU 渲染（无 GPU 机器需要）")
        form.addRow("", self._disable_gpu_cb)
        self._hide_to_tray_cb = QCheckBox("关闭窗口时最小化到托盘")
        form.addRow("", self._hide_to_tray_cb)
        self._auto_start_cb = QCheckBox("启动应用时自动启动服务器")
        form.addRow("", self._auto_start_cb)
        self._auto_restart_cb = QCheckBox("服务器崩溃时自动重启")
        form.addRow("", self._auto_restart_cb)

        layout.addLayout(form)

        # Buttons
        buttons = QHBoxLayout()
        save_btn = QPushButton("保存")
        save_btn.setDefault(True)
        save_btn.clicked.connect(self._save)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        buttons.addStretch()
        buttons.addWidget(cancel_btn)
        buttons.addWidget(save_btn)
        layout.addLayout(buttons)

    def _load_values(self) -> None:
        c = self._config
        self._repo_dir_edit.setText(c.repo_dir)
        self._update_repo_hint()
        self._port_spin.setValue(c.port)
        self._zoom_spin.setValue(c.zoom)
        self._shortcut_edit.setText(c.global_shortcut)
        self._editor_edit.setText(c.editor)
        self._disable_gpu_cb.setChecked(c.disable_gpu)
        self._hide_to_tray_cb.setChecked(c.hide_to_tray)
        self._auto_start_cb.setChecked(c.auto_start_server)
        self._auto_restart_cb.setChecked(c.auto_restart_on_crash)

    def _update_repo_hint(self) -> None:
        path = self._repo_dir_edit.text().strip()
        if is_valid_dsh_repo(path):
            self._repo_dir_hint.setText("✓ 有效检出")
            self._repo_dir_hint.setStyleSheet("color: #67c23a; font-size: 12px;")
        else:
            self._repo_dir_hint.setText("⚠ 未检测到有效检出（需含 apps/cli/src/bin.ts）")
            self._repo_dir_hint.setStyleSheet("color: #e6a23c; font-size: 12px;")

    def _pick_repo_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, "选择 deepseek-harness 检出目录", self._repo_dir_edit.text()
        )
        if path:
            self._repo_dir_edit.setText(path)
            self._update_repo_hint()

    def _save(self) -> None:
        c = self._config
        c.repo_dir = self._repo_dir_edit.text().strip() or c.repo_dir
        c.port = self._port_spin.value()
        c.zoom = self._zoom_spin.value()
        c.global_shortcut = self._shortcut_edit.text().strip()
        c.editor = self._editor_edit.text().strip()
        c.disable_gpu = self._disable_gpu_cb.isChecked()
        c.hide_to_tray = self._hide_to_tray_cb.isChecked()
        c.auto_start_server = self._auto_start_cb.isChecked()
        c.auto_restart_on_crash = self._auto_restart_cb.isChecked()
        c.save()
        self.accept()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt signature
        super().showEvent(event)
        self._repo_dir_edit.textChanged.connect(self._update_repo_hint)
