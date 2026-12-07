
# components/alerts/save_alert.py

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QHBoxLayout,
    QFrame,
)


class SaveAlert(QDialog):
    def __init__(
        self,
        parent=None,
        success=True,
        message=None,
        details=None
    ):
        super().__init__(parent)

        self.success = success

        self.setWindowTitle("NOV Engine")
        self.setFixedSize(360, 210)
        self.setWindowFlags(
            Qt.Dialog | Qt.FramelessWindowHint
        )
        self.setModal(True)

        self._setup_ui(message, details)

    def _setup_ui(self, message, details):
        self.setStyleSheet("""
            QDialog {
                border-radius: 8px;
                color: #d4d4d4;
                font-family: "Segoe UI", Arial;
            }

            QLabel#Title {
                color: #ffffff;
                font-size: 16px;
                font-weight: bold;
            }

            QLabel#Message {
                color: #cccccc;
                font-size: 12px;
            }

            QLabel#Details {
                color: #858585;
                font-size: 10px;
            }

            QLabel#StatusIcon {
                font-size: 25px;
                font-weight: bold;
            }

            QPushButton#ConfirmBtn {
                background-color: #3c82c5;
                color: white;
                border: none;
                border-radius: 4px;
                min-width: 75px;
                padding: 7px 16px;
                font-weight: bold;
            }

            QPushButton#ConfirmBtn:hover {
                background-color: #4a96df;
            }

            QPushButton#CloseBtn {
                background-color: transparent;
                color: #999999;
                border: none;
                font-size: 16px;
                padding: 2px 7px;
            }

            QPushButton#CloseBtn:hover {
                color: white;
                background-color: #3a3a3a;
            }

            QFrame#Separator {
                background-color: #3a3a3a;
                border: none;
                max-height: 1px;
            }
        """)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 12, 18, 16)
        main_layout.setSpacing(10)

        # Header
        header = QHBoxLayout()

        app_label = QLabel("NOV ENGINE")
        app_label.setStyleSheet("""
            color: #888888;
            font-size: 10px;
            font-weight: bold;
            letter-spacing: 1px;
        """)

        close_btn = QPushButton("×")
        close_btn.setObjectName("CloseBtn")
        close_btn.setFixedSize(26, 26)
        close_btn.clicked.connect(self.accept)

        header.addWidget(app_label)
        header.addStretch()
        header.addWidget(close_btn)

        main_layout.addLayout(header)

        # Separator
        separator = QFrame()
        separator.setObjectName("Separator")
        main_layout.addWidget(separator)

        # Content
        content = QHBoxLayout()
        content.setSpacing(14)

        icon = QLabel("✓" if self.success else "!")
        icon.setObjectName("StatusIcon")
        icon.setAlignment(Qt.AlignCenter)
        icon.setFixedSize(42, 42)

        if self.success:
            icon.setStyleSheet("""
                color: #4caf50;
                background-color: #183b27;
                border-radius: 21px;
            """)
        else:
            icon.setStyleSheet("""
                color: #ff5c5c;
                background-color: #492323;
                border-radius: 21px;
            """)

        text_layout = QVBoxLayout()
        text_layout.setSpacing(6)

        title = QLabel(
            "Project Saved!" if self.success
            else "Save Failed!"
        )
        title.setObjectName("Title")

        if message is None:
            message = (
                "Your project has been saved successfully."
                if self.success
                else "Unable to save your project."
            )

        message_label = QLabel(message)
        message_label.setObjectName("Message")
        message_label.setWordWrap(True)

        text_layout.addWidget(title)
        text_layout.addWidget(message_label)

        if details:
            details_label = QLabel(details)
            details_label.setObjectName("Details")
            details_label.setWordWrap(True)
            details_label.setTextInteractionFlags(
                Qt.TextSelectableByMouse
            )
            text_layout.addWidget(details_label)

        content.addWidget(icon, alignment=Qt.AlignTop)
        content.addLayout(text_layout, 1)

        main_layout.addLayout(content)
        main_layout.addStretch()

        # Footer
        footer = QHBoxLayout()
        footer.addStretch()

        confirm_btn = QPushButton("OK")
        confirm_btn.setObjectName("ConfirmBtn")
        confirm_btn.setCursor(Qt.PointingHandCursor)
        confirm_btn.clicked.connect(self.accept)

        footer.addWidget(confirm_btn)
        main_layout.addLayout(footer)

    @staticmethod
    def success(parent=None, path=None):
        details = f"Location: {path}" if path else None

        alert = SaveAlert(
            parent=parent,
            success=True,
            message="Your project has been saved successfully.",
            details=details
        )
        alert.exec()

    @staticmethod
    def error(parent=None, error=None, path=None):
        details = []

        if path:
            details.append(f"Location: {path}")

        if error:
            details.append(f"Error: {error}")

        alert = SaveAlert(
            parent=parent,
            success=False,
            message="Something went wrong while saving your project.",
            details="\n".join(details) if details else None
        )
        alert.exec()
