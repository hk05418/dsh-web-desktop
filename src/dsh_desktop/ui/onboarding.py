"""First-run onboarding: welcome + DSH directory selection."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from ..config import Config, find_app_icon, is_valid_dsh_repo

_WELCOME_STYLE = """
QLabel#welcomeTitle { color: #e8e8e8; font-size: 20px; font-weight: bold; }
QLabel#welcomeSub { color: #aaa; font-size: 13px; }
QLabel#hintOk { color: #67c23a; font-size: 12px; }
QLabel#hintWarn { color: #e6a23c; font-size: 12px; }
"""


class OnboardingDialog(QDialog):
    """Welcome dialog: pick the deepseek-harness checkout to get started."""

    def __init__(self, config: Config, parent=None) -> None:
        super().__init__(parent)
        self._config = config
        self.setWindowTitle("欢迎使用 dsh-desktop")
        self.setModal(True)
        self.setMinimumWidth(460)
        self.setStyleSheet(_WELCOME_STYLE)
        self._build_ui()
        self._update_hint()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 20)
        layout.setSpacing(12)

        # Logo
        logo = QLabel()
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_path = find_app_icon()
        if icon_path is not None:
            logo.setPixmap(QPixmap(str(icon_path)).scaled(
                72, 72, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation))
        layout.addWidget(logo)

        # Title + subtitle
        title = QLabel("欢迎使用 dsh-desktop")
        title.setObjectName("welcomeTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        sub = QLabel("托管 dsh web 服务器，内嵌完整 DeepSeek Harness Web GUI。\n"
                     "请先选择 deepseek-harness 检出目录。")
        sub.setObjectName("welcomeSub")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(sub)
        layout.addSpacing(8)

        # Directory selection
        self._dir_edit = QLineEdit(self._config.repo_dir)
        browse_btn = QPushButton("浏览…")
        browse_btn.clicked.connect(self._pick_dir)
        dir_row = QHBoxLayout()
        dir_row.addWidget(self._dir_edit)
        dir_row.addWidget(browse_btn)
        layout.addLayout(dir_row)
        self._dir_edit.textChanged.connect(lambda: self._update_hint())

        self._hint = QLabel("")
        layout.addWidget(self._hint)

        layout.addStretch()

        # Buttons
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("开始使用")
        ok_btn.setDefault(True)
        ok_btn.clicked.connect(self._accept)
        buttons.addWidget(cancel_btn)
        buttons.addWidget(ok_btn)
        layout.addLayout(buttons)

    def _pick_dir(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, "选择 deepseek-harness 检出目录", self._dir_edit.text()
        )
        if path:
            self._dir_edit.setText(path)

    def _update_hint(self) -> None:
        path = self._dir_edit.text().strip()
        if is_valid_dsh_repo(path):
            self._hint.setObjectName("hintOk")
            self._hint.setText("✓ 有效检出")
        else:
            self._hint.setObjectName("hintWarn")
            self._hint.setText("⚠ 未检测到有效检出（需含 apps/cli/src/bin.ts）")
        # Re-polish so the objectName style change takes effect.
        self._hint.style().unpolish(self._hint)
        self._hint.style().polish(self._hint)

    def _accept(self) -> None:
        path = self._dir_edit.text().strip()
        if not is_valid_dsh_repo(path):
            # Allow proceeding with a non-valid dir (the user may know better);
            # _ensure_repo_dir will re-prompt if it's truly unusable.
            pass
        self._config.repo_dir = path or self._config.repo_dir
        self._config.onboarding_done = True
        self._config.save()
        self.accept()


def show_onboarding(config: Config) -> None:
    """Show the onboarding dialog (first run)."""
    dialog = OnboardingDialog(config)
    dialog.exec()
