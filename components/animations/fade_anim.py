# /components/animations/fade_anim.py
from PySide6.QtCore import QPropertyAnimation, QEasingCurve
from PySide6.QtWidgets import QWidget, QGraphicsOpacityEffect

FADE_IN_TEMPLATE = {
    "id": "fade_in",
    "name": "Fade In",
    "badge": "◐+",
    "accent": "#3fb950",
    "category": "Universal",
    "target_types": ["panel", "dialog_box", "single_text_pro", "text"],
    "description": "Memunculkan objek secara halus dari transparan ke penuh.",
    "defaults": {
        "type": "fade_in",
        "name": "Fade In",
        "duration_ms": 450,
        "delay_ms": 0,
    },
}

FADE_OUT_TEMPLATE = {
    "id": "fade_out",
    "name": "Fade Out",
    "badge": "◑-",
    "accent": "#f85149",
    "category": "Universal",
    "target_types": ["panel", "dialog_box", "single_text_pro", "text"],
    "description": "Menghilangkan objek secara halus menuju transparan.",
    "defaults": {
        "type": "fade_out",
        "name": "Fade Out",
        "duration_ms": 450,
        "delay_ms": 0,
    },
}


def run_fade_animation(
    widget: QWidget,
    cfg: dict,
    duration: int,
    node_data: dict = None,
    scale: float = 1.0,
) -> list:
    """Menjalankan Fade In atau Fade Out dan mengembalikan list QPropertyAnimation aktif."""
    atype = cfg.get("type")
    effect = widget.graphicsEffect()
    if not isinstance(effect, QGraphicsOpacityEffect):
        effect = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(effect)

    anim = QPropertyAnimation(effect, b"opacity", widget)
    anim.setDuration(duration)

    if atype == "fade_in":
        effect.setOpacity(0.0)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.OutCubic)
    else:  # fade_out
        effect.setOpacity(1.0)
        anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.InCubic)

    anim.start()
    return [anim]