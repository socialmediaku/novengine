# /components/functions/inspector/typography_section.py
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel,
    QTextEdit, QSpinBox, QPushButton, QColorDialog
)
from components.functions.inspector.scrubby_widget import ScrubLabel, should_record_history


class TypographySection(QWidget):
    """Komponen reusable Text Content + Typography & Alignment untuk Text & Text Pro."""

    def __init__(self, item_data: dict, manager, parent=None):
        super().__init__(parent)
        self.item_id = item_data["id"]
        self.manager = manager
        self._is_syncing = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        layout.addWidget(self._header("Text Content"))
        self.txt_editor = QTextEdit()
        self.txt_editor.setFixedHeight(76)
        self.txt_editor.setPlainText(str(item_data.get("text", "")))
        self.txt_editor.textChanged.connect(
            lambda: not self._is_syncing and self.manager.update_item_properties(
                self.item_id, {"text": self.txt_editor.toPlainText()}
            )
        )
        layout.addWidget(self.txt_editor)

        layout.addWidget(self._header("Typography & Alignment"))
        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 0)
        form.setSpacing(6)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)

        self.sb_font_size = QSpinBox()
        self.sb_font_size.setRange(8, 160)
        self.sb_font_size.setValue(int(item_data.get("font_size", 22)))
        self.sb_font_size.valueChanged.connect(
            lambda v: not self._is_syncing and self.manager.update_item_properties(
                self.item_id,
                {"font_size": v},
                record_history=should_record_history(self.sb_font_size),
            )
        )
        form.addRow(ScrubLabel("Font Size:", self.sb_font_size, self.manager, step_px=3), self.sb_font_size)

        self.btn_text_col = QPushButton(str(item_data.get("text_color", "#ffffff")))
        self.btn_text_col.clicked.connect(self._pick_text_color)
        form.addRow("Text Color:", self.btn_text_col)

        align_bar = QHBoxLayout()
        align_bar.setSpacing(4)
        self.align_buttons = {}
        curr_align = str(item_data.get("align", "left")).lower()
        for val, label in [("left", "Left"), ("center", "Center"), ("right", "Right")]:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setChecked(curr_align == val)
            btn.clicked.connect(lambda _, v=val: self._set_alignment(v))
            align_bar.addWidget(btn)
            self.align_buttons[val] = btn
        form.addRow("Align:", align_bar)

        style_bar = QHBoxLayout()
        style_bar.setSpacing(4)
        self.style_buttons = {}
        for key, label in [("bold", "Bold"), ("italic", "Italic"), ("underline", "Underline")]:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setChecked(bool(item_data.get(key, False)))
            btn.toggled.connect(
                lambda c, k=key: not self._is_syncing and self.manager.update_item_properties(self.item_id, {k: c})
            )
            style_bar.addWidget(btn)
            self.style_buttons[key] = btn
        form.addRow("Style:", style_bar)

        layout.addLayout(form)

    def _header(self, title: str) -> QLabel:
        lbl = QLabel(title)
        lbl.setStyleSheet(
            "color: #cccccc; font-size: 11px; font-weight: bold; "
            "border-bottom: 1px solid #3c3c3c; padding-bottom: 3px; margin-top: 4px;"
        )
        return lbl

    def _pick_text_color(self):
        latest = self.manager.get_item_by_id(self.item_id)
        if not latest:
            return
        col = QColorDialog.getColor(QColor(latest.get("text_color", "#ffffff")), self, "Pilih Warna Teks")
        if col.isValid():
            self.manager.update_item_properties(self.item_id, {"text_color": col.name()})
            self.sync_from_data(self.manager.get_item_by_id(self.item_id))

    def _set_alignment(self, align_val: str):
        if self._is_syncing:
            return
        self.manager.update_item_properties(self.item_id, {"align": align_val})
        self.sync_from_data(self.manager.get_item_by_id(self.item_id))

    def sync_from_data(self, latest: dict):
        if not latest:
            return
        self._is_syncing = True
        try:
            if not self.txt_editor.hasFocus():
                new_txt = str(latest.get("text", ""))
                if self.txt_editor.toPlainText() != new_txt:
                    self.txt_editor.setPlainText(new_txt)
            if not self.sb_font_size.hasFocus():
                self.sb_font_size.setValue(int(latest.get("font_size", 22)))
            self.btn_text_col.setText(str(latest.get("text_color", "#ffffff")))

            curr_align = str(latest.get("align", "left")).lower()
            for val, btn in self.align_buttons.items():
                btn.setChecked(val == curr_align)
            for key, btn in self.style_buttons.items():
                btn.setChecked(bool(latest.get(key, False)))
        finally:
            self._is_syncing = False