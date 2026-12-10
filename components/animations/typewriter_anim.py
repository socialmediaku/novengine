# /components/animations/typewriter_anim.py
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QLabel

TYPEWRITER_TEMPLATE = {
    "id": "typewriter",
    "name": "Typewriter",
    "badge": "Aa|",
    "accent": "#4da6ff",
    "category": "Text",
    "target_types": ["dialog_text", "dialog_name", "text"],
    "description": "Menampilkan teks huruf demi huruf secara bertahap.",
    "defaults": {
        "type": "typewriter",
        "name": "Typewriter",
        "speed_ms": 30,
        "delay_ms": 0,
    },
}


def get_typewriter_updates(template_defaults: dict) -> dict:
    """Mengembalikan properti tambahan khusus node saat Typewriter dipasang."""
    return {
        "typewriter": True,
        "type_speed": template_defaults.get("speed_ms", 30),
    }


class TypewriterRunner:
    """Menjalankan animasi teks ketik pada QLabel di Gameplay."""

    def __init__(self, label_widget: QLabel, full_text: str, cfg: dict):
        self.label = label_widget
        self.full_text = str(full_text)
        self.speed_ms = max(5, int(cfg.get("speed_ms", 30)))
        self.delay_ms = max(0, int(cfg.get("delay_ms", 0)))
        self._index = 0
        self._is_finished = False

        self._delay_timer = QTimer(self.label)
        self._delay_timer.setSingleShot(True)
        self._delay_timer.timeout.connect(self._begin_typing)

        self._char_timer = QTimer(self.label)
        self._char_timer.timeout.connect(self._tick)

    def start(self):
        self.label.setText("")
        self._index = 0
        self._is_finished = False
        if not self.full_text:
            self._is_finished = True
            return
        if self.delay_ms > 0:
            self._delay_timer.start(self.delay_ms)
        else:
            self._begin_typing()

    def _begin_typing(self):
        self._char_timer.start(self.speed_ms)

    def _tick(self):
        self._index += 1
        self.label.setText(self.full_text[:self._index])
        if self._index >= len(self.full_text):
            self.finish()

    def finish(self):
        self._delay_timer.stop()
        self._char_timer.stop()
        self.label.setText(self.full_text)
        self._is_finished = True