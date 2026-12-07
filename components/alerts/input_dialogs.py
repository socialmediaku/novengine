# /components/alerts/input_dialogs.py
import os
from PySide6.QtCore import Qt, QPoint
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QFrame
)


ALERT_DIALOG_STYLE = """
QDialog#NovAlertDialog {
    background: transparent;
}

QFrame#AlertContainer {
    background-color: #1c1c1e;
    border: 1px solid #303035;
    border-radius: 8px;
    color: #e4e4e7;
    font-family: "Segoe UI", sans-serif;
    font-size: 11px;
}

QLabel#AlertTitle {
    color: #f4f4f5;
    font-size: 12px;
    font-weight: 600;
    background: transparent;
}

QLabel#AlertSubtitle {
    color: #9ca3af;
    font-size: 11px;
    background: transparent;
}

QLabel#AlertError {
    color: #e57373;
    font-size: 10px;
    background: transparent;
}

QLineEdit {
    background-color: #252528;
    border: 1px solid #36363b;
    border-radius: 5px;
    color: #f4f4f5;
    padding: 5px 9px;
    min-height: 24px;
    font-size: 11px;
    selection-background-color: #52525b;
    selection-color: #ffffff;
}

QLineEdit:hover {
    border: 1px solid #48484f;
}

QLineEdit:focus {
    border: 1px solid #71717a;
    background-color: #28282c;
}

QPushButton {
    background-color: #27272a;
    border: 1px solid #36363b;
    border-radius: 5px;
    color: #d4d4d8;
    padding: 4px 14px;
    min-height: 24px;
    font-size: 11px;
}

QPushButton:hover {
    background-color: #323236;
    border: 1px solid #4a4a52;
    color: #ffffff;
}

QPushButton:pressed {
    background-color: #202023;
}

QPushButton#BtnPrimary {
    background-color: #e4e4e7;
    border: 1px solid #e4e4e7;
    color: #18181b;
    font-weight: 600;
}

QPushButton#BtnPrimary:hover {
    background-color: #ffffff;
    border: 1px solid #ffffff;
}

QPushButton#BtnPrimary:pressed {
    background-color: #d4d4d8;
}

QPushButton#BtnPrimary:disabled {
    background-color: #27272a;
    border: 1px solid #323236;
    color: #52525b;
}
"""

HIDDEN_ENGINE_EXTS = (".dialog.json", ".novscene")


def _strip_engine_ext(name: str) -> tuple[str, str]:
    """Memisahkan nama dasar dengan ekstensi internal (.dialog.json / .novscene)."""
    lower = name.lower()
    for ext in HIDDEN_ENGINE_EXTS:
        if lower.endswith(ext):
            return name[: -len(ext)], name[-len(ext) :]
    return name, ""


class NovTextPromptDialog(QDialog):
    """Pop-up input minimalis dan monokrom untuk Create Folder dan Rename di NOV Engine."""

    def __init__(
        self,
        title: str,
        subtitle: str,
        default_text: str = "",
        placeholder: str = "",
        confirm_text: str = "OK",
        select_stem_only: bool = False,
        existing_names: set[str] | None = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setObjectName("NovAlertDialog")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedWidth(340)
        self.setStyleSheet(ALERT_DIALOG_STYLE)

        self._drag_offset: QPoint | None = None
        self._initial_text = default_text.strip()
        self._existing_names = {n.lower() for n in (existing_names or set())}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        container = QFrame()
        container.setObjectName("AlertContainer")
        outer.addWidget(container)

        body = QVBoxLayout(container)
        body.setContentsMargins(16, 14, 16, 14)
        body.setSpacing(8)

        lbl_title = QLabel(title)
        lbl_title.setObjectName("AlertTitle")
        body.addWidget(lbl_title)

        lbl_sub = QLabel(subtitle)
        lbl_sub.setObjectName("AlertSubtitle")
        lbl_sub.setWordWrap(True)
        body.addWidget(lbl_sub)

        self.input_edit = QLineEdit()
        self.input_edit.setText(default_text)
        self.input_edit.setPlaceholderText(placeholder)
        body.addWidget(self.input_edit)

        self.lbl_error = QLabel("")
        self.lbl_error.setObjectName("AlertError")
        self.lbl_error.setVisible(False)
        body.addWidget(self.lbl_error)

        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(0, 6, 0, 0)
        btn_row.setSpacing(8)
        btn_row.addStretch(1)

        self.btn_cancel = QPushButton("Batal")
        self.btn_cancel.setCursor(Qt.PointingHandCursor)
        self.btn_cancel.clicked.connect(self.reject)

        self.btn_confirm = QPushButton(confirm_text)
        self.btn_confirm.setObjectName("BtnPrimary")
        self.btn_confirm.setCursor(Qt.PointingHandCursor)
        self.btn_confirm.setDefault(True)
        self.btn_confirm.clicked.connect(self._on_confirm)

        btn_row.addWidget(self.btn_cancel)
        btn_row.addWidget(self.btn_confirm)
        body.addLayout(btn_row)

        self.input_edit.textChanged.connect(self._validate_input)
        self.input_edit.returnPressed.connect(self._on_confirm)

        self._validate_input(default_text)
        self.input_edit.setFocus()

        if select_stem_only and "." in default_text and not default_text.startswith("."):
            end_idx = default_text.rfind(".")
            if end_idx > 0:
                self.input_edit.setSelection(0, end_idx)
            else:
                self.input_edit.selectAll()
        else:
            self.input_edit.selectAll()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and (event.buttons() & Qt.LeftButton):
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def _validate_input(self, text: str):
        clean = text.strip()
        if not clean:
            self.lbl_error.setVisible(False)
            self.btn_confirm.setEnabled(False)
            return

        if clean.lower() in self._existing_names and clean.lower() != self._initial_text.lower():
            self.lbl_error.setText("Nama tersebut sudah digunakan.")
            self.lbl_error.setVisible(True)
            self.btn_confirm.setEnabled(False)
            return

        self.lbl_error.setVisible(False)
        self.btn_confirm.setEnabled(True)

    def _on_confirm(self):
        if self.btn_confirm.isEnabled() and self.input_edit.text().strip():
            self.accept()

    def get_value(self) -> str:
        return self.input_edit.text().strip()


def show_create_folder_dialog(parent=None, target_dir: str = "") -> tuple[str, bool]:
    """Menampilkan pop-up Create Folder dan mengembalikan (nama_folder, ok)."""
    existing = set()
    if target_dir and os.path.isdir(target_dir):
        existing = set(os.listdir(target_dir))

    dlg = NovTextPromptDialog(
        title="New Folder",
        subtitle="Masukkan nama folder baru:",
        default_text="",
        placeholder="Nama folder...",
        confirm_text="Buat",
        select_stem_only=False,
        existing_names=existing,
        parent=parent,
    )
    ok = dlg.exec() == QDialog.Accepted
    return (dlg.get_value() if ok else ""), ok


def show_rename_dialog(
    parent=None,
    current_name: str = "",
    is_dir: bool = False,
    target_dir: str = "",
) -> tuple[str, bool]:
    """
    Menampilkan pop-up Rename tanpa menampilkan ekstensi .dialog.json maupun .novscene
    agar aman dari perubahan ekstensi yang menyebabkan bug.
    """
    display_name = current_name
    locked_ext = ""
    if not is_dir:
        display_name, locked_ext = _strip_engine_ext(current_name)

    existing = set()
    if target_dir and os.path.isdir(target_dir):
        for entry in os.listdir(target_dir):
            if locked_ext:
                entry_stem, entry_ext = _strip_engine_ext(entry)
                if entry_ext.lower() == locked_ext.lower():
                    existing.add(entry_stem)
                else:
                    existing.add(entry)
            else:
                existing.add(entry)

    label_kind = "folder" if is_dir else "file"
    dlg = NovTextPromptDialog(
        title="Rename",
        subtitle=f"Ubah nama {label_kind} '{display_name}':",
        default_text=display_name,
        placeholder=f"Nama {label_kind} baru...",
        confirm_text="Simpan",
        select_stem_only=(not is_dir and not locked_ext),
        existing_names=existing,
        parent=parent,
    )
    ok = dlg.exec() == QDialog.Accepted
    return (dlg.get_value() if ok else ""), ok