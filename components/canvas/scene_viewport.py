# /components/canvas/scene_viewport.py
import os
import json
import copy
import math
from PySide6.QtCore import Qt, QRect, QPoint, QPointF, QSize, QTimer, QEvent
from PySide6.QtGui import QColor, QPainter, QPen, QBrush, QIcon, QKeySequence, QShortcut, QTransform
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QComboBox, QHBoxLayout, QSizePolicy,
    QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox, QPushButton,
    QMenu, QInputDialog, QMessageBox
)

from components.functions.add_item import RESOLUTION_PRESETS
from components.functions.animation_templates import (
    ANIMATION_MIME_TYPE, apply_animation_template_to_node, AnimationRuntimePlayer
)
from components.items.scene_item import InlineSceneRenameEditor, paint_scene_background
from components.items.panel_item import trigger_panel_double_click, paint_panel_item
from components.items.text_item import paint_text_item, paint_dialog_box, InlineTextCanvasEditor
from components.items.text_pro_item import is_text_pro_type, paint_text_pro_item


_CANVAS_DRAG = {"active": False}


def is_empty_dialog_container(node_data: dict) -> bool:
    """Mengembalikan True jika node adalah dialog_box kosong (Empty GameObject wadah Sequence)."""
    if not node_data or node_data.get("type") != "dialog_box":
        return False
    return bool(
        node_data.get("is_container")
        or node_data.get("empty_object")
        or node_data.get("render_box") is False
        or int(node_data.get("width", 1)) <= 0
    )


def is_visual_dialog_box(node_data: dict) -> bool:
    """Mengembalikan True jika node adalah Single Dialog Box visual (bukan container kosong & bukan panel)."""
    if not node_data or node_data.get("type") != "dialog_box":
        return False
    return not is_empty_dialog_container(node_data)


def is_clamping_parent(node_data: dict) -> bool:
    """Mengembalikan True jika node parent mengurung child di dalam batas width/height-nya."""
    if not node_data or is_empty_dialog_container(node_data):
        return False
    if node_data.get("type") == "dialog_box":
        return True
    if node_data.get("type") == "panel" and (
        node_data.get("clamp_children") or node_data.get("role") == "dialog_text_panel"
    ):
        return True
    return False


def compute_draw_order(scene: dict) -> list:
    nodes = scene.get("nodes", [])
    scene_id = scene["id"]
    children_map = {}
    for n in nodes:
        pid = n.get("parent_id", scene_id)
        children_map.setdefault(pid, []).append(n)

    ordered = []

    def _visit(parent_id: str):
        for node in reversed(children_map.get(parent_id, [])):
            ordered.append(node)
            _visit(node["id"])

    _visit(scene_id)
    return ordered


def is_node_effectively_visible(node_data: dict, manager) -> bool:
    curr = node_data
    while curr:
        if not curr.get("visible", True):
            return False
        pid = curr.get("parent_id")
        if not pid:
            break
        curr = manager.get_item_by_id(pid)
    return True


def compute_global_transform(node_data: dict, manager) -> tuple[float, float, float, float, float]:
    vx = float(node_data.get("x", 0))
    vy = float(node_data.get("y", 0))
    vw = float(node_data.get("width", 100))
    vh = float(node_data.get("height", 40))
    local_angle = float(node_data.get("rotation", 0))

    pid = node_data.get("parent_id")
    parent_node = manager.get_item_by_id(pid) if pid else None
    if parent_node and parent_node.get("type") != "scene" and not is_empty_dialog_container(parent_node):
        px, py, pw, ph, p_angle = compute_global_transform(parent_node, manager)

        p_cx = px + pw * 0.5
        p_cy = py + ph * 0.5

        c_cx0 = px + vx + vw * 0.5
        c_cy0 = py + vy + vh * 0.5

        rad = math.radians(p_angle)
        cos_a = math.cos(rad)
        sin_a = math.sin(rad)
        dx = c_cx0 - p_cx
        dy = c_cy0 - p_cy

        c_cx = p_cx + (dx * cos_a - dy * sin_a)
        c_cy = p_cy + (dx * sin_a + dy * cos_a)

        return (c_cx - vw * 0.5, c_cy - vh * 0.5, vw, vh, p_angle + local_angle)

    return (vx, vy, vw, vh, local_angle)


def compute_rotated_bounding_box(cx: float, cy: float, w: float, h: float, angle_deg: float, pad: int = 18) -> QRect:
    rad = math.radians(angle_deg)
    cos_a = abs(math.cos(rad))
    sin_a = abs(math.sin(rad))
    bw = max(24, round(w * cos_a + h * sin_a)) + pad * 2
    bh = max(24, round(w * sin_a + h * cos_a)) + pad * 2
    return QRect(round(cx - bw * 0.5), round(cy - bh * 0.5), bw, bh)


def paint_panel_with_rotation(painter: QPainter, rect: QRect, node_data: dict, scale: float, angle_override: float = None):
    painter.save()
    angle = float(node_data.get("rotation", 0)) if angle_override is None else float(angle_override)
    if angle != 0:
        center = rect.center()
        painter.translate(center)
        painter.rotate(angle)
        painter.translate(-center)
    paint_panel_item(painter, rect, node_data, scale)
    painter.restore()


class DialogControlBarWidget(QWidget):
    """
    Bar tombol kontrol khusus Dialog Box (Auto, Save, Load, Prev, Next).
    Tampil sebagai preview non-destruktif di Editor dan tombol aktif penuh di Gameplay.
    """

    CONTROL_ORDER = ("prev", "auto", "save", "load", "next")
    DEFAULT_LABELS = {
        "prev": "Prev",
        "auto": "Auto",
        "save": "Save",
        "load": "Load",
        "next": "Next",
    }

    def __init__(self, interactive: bool = False, action_callback=None, parent=None):
        super().__init__(parent)
        self.interactive = interactive
        self.action_callback = action_callback
        self._buttons: dict[str, QPushButton] = {}
        self._auto_active = False

        self.setAttribute(Qt.WA_TranslucentBackground, True)
        if not interactive:
            self.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        for key in self.CONTROL_ORDER:
            btn = QPushButton(self.DEFAULT_LABELS[key], self)
            btn.setCursor(Qt.PointingHandCursor if interactive else Qt.ArrowCursor)
            btn.setFocusPolicy(Qt.NoFocus)
            if key == "auto":
                btn.setCheckable(True)
            if interactive and callable(self.action_callback):
                btn.clicked.connect(lambda _=False, k=key: self.action_callback(k))
            layout.addWidget(btn)
            self._buttons[key] = btn

        self._apply_styles(1.0)

    def _apply_styles(self, scale: float):
        font_px = max(9, min(14, round(11 * scale)))
        pad_v = max(2, round(3 * scale))
        pad_h = max(6, round(9 * scale))
        radius = max(3, round(5 * scale))

        base_style = f"""
            QPushButton {{
                background-color: rgba(24, 28, 38, 225);
                color: #e2e8f0;
                border: 1px solid #475569;
                border-radius: {radius}px;
                padding: {pad_v}px {pad_h}px;
                font-size: {font_px}px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background-color: #334155;
                border: 1px solid #4da6ff;
                color: #ffffff;
            }}
            QPushButton:checked {{
                background-color: #1d4ed8;
                border: 1px solid #60a5fa;
                color: #ffffff;
            }}
        """
        for btn in self._buttons.values():
            btn.setStyleSheet(base_style)

    def set_auto_active(self, active: bool):
        self._auto_active = bool(active)
        btn = self._buttons.get("auto")
        if btn:
            btn.blockSignals(True)
            btn.setChecked(self._auto_active)
            btn.setText("Auto: ON" if self._auto_active else self._base_auto_label)
            btn.blockSignals(False)
            self.adjustSize()

    def sync_from_node(self, node_data: dict, box_rect: QRect, scale: float):
        if not is_visual_dialog_box(node_data) or not node_data.get("show_controls", True):
            self.hide()
            return

        controls = node_data.get("controls") or {}
        any_visible = False
        for key in self.CONTROL_ORDER:
            cfg = controls.get(key) if isinstance(controls.get(key), dict) else {}
            enabled = cfg.get("enabled", True)
            label = str(cfg.get("label") or self.DEFAULT_LABELS[key])
            btn = self._buttons[key]
            btn.setVisible(bool(enabled))
            if key == "auto":
                self._base_auto_label = label
                btn.setText("Auto: ON" if self._auto_active else label)
            else:
                btn.setText(label)
            if enabled:
                any_visible = True

        if not any_visible:
            self.hide()
            return

        self._apply_styles(scale)
        self.adjustSize()

        margin = max(6, round(10 * scale))
        pos_mode = str(node_data.get("controls_position", "top_right"))
        bw = self.width()
        bh = self.height()

        if pos_mode == "bottom_right":
            x = max(box_rect.left() + margin, box_rect.right() - bw - margin)
            y = max(box_rect.top() + margin, box_rect.bottom() - bh - margin)
        else:
            x = max(box_rect.left() + margin, box_rect.right() - bw - margin)
            y = box_rect.top() + margin

        self.move(x, y)
        self.show()
        self.raise_()


class EditableCanvasItem(QWidget):
    """
    Widget interaktif pada Layar:
    - Move (V) + Smart Guides + Shift axis-lock
    - Text Tool (T)
    - Corner Outside Rotation + Shift snap 15°
    - Scale (S) / Resize handles + Smart Guides
    - Kontrol bar preview pada Dialog Box (Auto, Save, Load, Prev, Next)
    """

    HANDLE_SIZE = 8
    OUTER_ROTATE_MARGIN = 18

    def __init__(self, node_data: dict, manager, viewport_canvas, scene_viewport, parent=None):
        super().__init__(parent)
        self.item_id = node_data["id"]
        self.node_data = manager.get_item_by_id(self.item_id) or node_data
        self.manager = manager
        self.canvas = viewport_canvas
        self.scene_viewport = scene_viewport
        self.selected = False
        self.inline_editor = None

        self._drag_mode = None
        self._drag_start_global = QPoint()
        self._orig_virtual_rect = QRect()
        self._orig_rotation = 0
        self._rotate_start_cursor_angle = 0.0
        self._drag_start_snapshot = None
        self._global_angle = 0.0
        self._unrotated_local_rect = QRect()
        self._hover_corner_rotate = False
        self._is_hovered = False

        self.dialog_control_bar = DialogControlBarWidget(interactive=False, parent=self)
        self.dialog_control_bar.hide()

        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_Hover, True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.sync_from_data()

    def _get_parent_bounds(self) -> tuple[int, int]:
        pid = self.node_data.get("parent_id")
        parent_node = self.manager.get_item_by_id(pid)
        if is_clamping_parent(parent_node):
            return max(80, int(parent_node["width"])), max(60, int(parent_node["height"]))
        return self.manager.canvas_width, self.manager.canvas_height

    def sync_from_data(self):
        latest = self.manager.get_item_by_id(self.item_id)
        if latest:
            self.node_data = latest

        if is_empty_dialog_container(self.node_data) or not is_node_effectively_visible(self.node_data, self.manager):
            self.hide()
            return
        elif not self.isVisible():
            self.show()

        scale = self.canvas.get_scale()
        max_w, max_h = self._get_parent_bounds()

        is_dialog_text = (
            self.node_data.get("type") in ("dialog_name", "dialog_text")
            or self.node_data.get("role") in ("dialog_name", "dialog_text")
        )
        min_w = 30 if is_dialog_text else 40
        min_h = 24 if is_dialog_text else 30

        vw = max(min_w, min(int(self.node_data["width"]), max_w))
        vh = max(min_h, min(int(self.node_data["height"]), max_h))
        vx = max(0, min(int(self.node_data["x"]), max_w - vw))
        vy = max(0, min(int(self.node_data["y"]), max_h - vh))

        self.node_data["x"] = vx
        self.node_data["y"] = vy
        self.node_data["width"] = vw
        self.node_data["height"] = vh

        gx, gy, gw, gh, g_angle = compute_global_transform(self.node_data, self.manager)
        self._global_angle = g_angle

        sw = max(16, round(gw * scale))
        sh = max(14, round(gh * scale))
        scx = (gx + gw * 0.5) * scale
        scy = (gy + gh * 0.5) * scale

        bbox = compute_rotated_bounding_box(scx, scy, sw, sh, g_angle, pad=self.OUTER_ROTATE_MARGIN)
        self.setGeometry(bbox)

        self._unrotated_local_rect = QRect(
            (bbox.width() - sw) // 2,
            (bbox.height() - sh) // 2,
            sw,
            sh
        )

        if is_visual_dialog_box(self.node_data):
            self.dialog_control_bar.sync_from_node(self.node_data, self._unrotated_local_rect, scale)
        else:
            self.dialog_control_bar.hide()

        if self.inline_editor:
            self.inline_editor.setGeometry(self._unrotated_local_rect)
            self.inline_editor.apply_visual_style(scale)
        self.update()

    def set_selected(self, state: bool):
        self.selected = state
        if state:
            self.raise_()
            if not self.inline_editor:
                self.setFocus()
        self.update()

    def update_hover_from_global_pos(self, global_pos: QPoint):
        if not self.isVisible():
            self._set_hovered(False)
            return
        local_widget_pos = self.mapFromGlobal(global_pos)
        local_box_pos = self._to_unrotated_local(local_widget_pos)
        self._set_hovered(self._unrotated_local_rect.contains(local_box_pos))

    def _set_hovered(self, state: bool):
        if not state and not self._is_hovered:
            return
        latest = self.manager.get_item_by_id(self.item_id) or self.node_data
        is_pro = is_text_pro_type(latest.get("type", ""))
        new_state = bool(state and is_pro)
        if new_state != self._is_hovered:
            self._is_hovered = new_state
            self.update()

    def _to_unrotated_local(self, pos: QPoint) -> QPoint:
        if self._global_angle == 0:
            return pos
        c = QPointF(self._unrotated_local_rect.center())
        t = QTransform()
        t.translate(c.x(), c.y())
        t.rotate(-self._global_angle)
        t.translate(-c.x(), -c.y())
        return t.map(QPointF(pos)).toPoint()

    def _handle_rects(self) -> dict:
        r = self._unrotated_local_rect
        s = self.HANDLE_SIZE
        hs = s // 2
        return {
            "tl": QRect(r.left() - hs, r.top() - hs, s, s),
            "tc": QRect(r.center().x() - hs, r.top() - hs, s, s),
            "tr": QRect(r.right() - hs + 1, r.top() - hs, s, s),
            "ml": QRect(r.left() - hs, r.center().y() - hs, s, s),
            "mr": QRect(r.right() - hs + 1, r.center().y() - hs, s, s),
            "bl": QRect(r.left() - hs, r.bottom() - hs + 1, s, s),
            "bc": QRect(r.center().x() - hs, r.bottom() - hs + 1, s, s),
            "br": QRect(r.right() - hs + 1, r.bottom() - hs + 1, s, s),
        }

    def _outer_corner_rotate_zones(self) -> list[QRect]:
        r = self._unrotated_local_rect
        m = self.OUTER_ROTATE_MARGIN
        return [
            QRect(r.left() - m, r.top() - m, m + 4, m + 4),
            QRect(r.right() - 3, r.top() - m, m + 4, m + 4),
            QRect(r.left() - m, r.bottom() - 3, m + 4, m + 4),
            QRect(r.right() - 3, r.bottom() - 3, m + 4, m + 4),
        ]

    def _hit_test(self, pos: QPoint):
        tool = self.scene_viewport.current_tool
        if tool == "text":
            return "text_place"

        local_pos = self._to_unrotated_local(pos)
        box_rect = self._unrotated_local_rect

        if self.selected:
            if tool == "rotate":
                return "rotate"

            if tool in ("move", "scale"):
                for key, rect in self._handle_rects().items():
                    if rect.adjusted(-3, -3, 3, 3).contains(local_pos):
                        return key

            if not box_rect.contains(local_pos):
                for z in self._outer_corner_rotate_zones():
                    if z.contains(local_pos):
                        return "rotate"

        return "move" if tool != "rotate" else "rotate"

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        draw_rect = self._unrotated_local_rect
        scale = self.canvas.get_scale()

        latest = self.manager.get_item_by_id(self.item_id) or self.node_data
        self.node_data = latest

        node_type = self.node_data.get("type")
        if is_text_pro_type(node_type):
            painter.fillRect(draw_rect, QColor(0, 0, 0, 1))

        if node_type == "panel":
            paint_panel_with_rotation(painter, draw_rect, self.node_data, scale, angle_override=self._global_angle)
        elif is_visual_dialog_box(self.node_data):
            paint_dialog_box(painter, draw_rect, self.node_data, scale, angle_override=self._global_angle)
        elif is_text_pro_type(node_type):
            paint_text_pro_item(
                painter, draw_rect, self.node_data, scale,
                is_hovered=self._is_hovered,
                hide_text=(self.inline_editor is not None),
                angle_override=self._global_angle
            )
        elif node_type == "text":
            paint_text_item(
                painter, draw_rect, self.node_data, scale,
                hide_text=(self.inline_editor is not None),
                angle_override=self._global_angle
            )

        if self.selected:
            tool = self.scene_viewport.current_tool
            is_rot_visual = (tool == "rotate" or self._hover_corner_rotate or self._drag_mode == "rotate")
            outline_col = QColor("#ffd166") if is_rot_visual else (
                QColor("#3fb950") if tool == "scale" else QColor("#4da6ff")
            )

            painter.save()
            if self._global_angle != 0:
                c = draw_rect.center()
                painter.translate(c)
                painter.rotate(self._global_angle)
                painter.translate(-c)

            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(outline_col, 1.5, Qt.DashLine))
            painter.drawRect(draw_rect.adjusted(0, 0, -1, -1))

            painter.setBrush(QBrush(outline_col if is_rot_visual or tool == "scale" else QColor("#ffffff")))
            painter.setPen(QPen(QColor("#1e1e1e"), 1))
            for h_rect in self._handle_rects().values():
                painter.drawRect(h_rect)

            if is_rot_visual:
                painter.setPen(QPen(QColor("#ffd166"), 1.6))
                painter.setBrush(Qt.NoBrush)
                off = 8
                arc_sz = 10
                corners = [
                    (draw_rect.left() - off, draw_rect.top() - off),
                    (draw_rect.right() + off - arc_sz, draw_rect.top() - off),
                    (draw_rect.left() - off, draw_rect.bottom() + off - arc_sz),
                    (draw_rect.right() + off - arc_sz, draw_rect.bottom() + off - arc_sz),
                ]
                for cx, cy in corners:
                    painter.drawEllipse(cx, cy, arc_sz, arc_sz)

            painter.restore()

    def leaveEvent(self, event):
        self._set_hovered(False)
        if self._hover_corner_rotate:
            self._hover_corner_rotate = False
            self.update()
        super().leaveEvent(event)

    def contextMenuEvent(self, event):
        self.manager.select_item_by_id(self.item_id)
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: #252526;
                border: 1px solid #3c3c3c;
                color: #e0e0e0;
                padding: 4px;
            }
            QMenu::item { padding: 5px 20px; }
            QMenu::item:selected { background-color: #37373d; }
        """)
        act_rename = menu.addAction("Rename")
        menu.addSeparator()
        act_delete = menu.addAction("Delete")

        chosen = menu.exec(event.globalPos())
        if chosen == act_rename:
            self._prompt_rename()
        elif chosen == act_delete:
            self.manager.delete_item(self.item_id)
        event.accept()

    def _prompt_rename(self):
        latest = self.manager.get_item_by_id(self.item_id) or self.node_data
        curr_name = str(latest.get("name", "Item"))
        new_name, ok = QInputDialog.getText(
            self,
            "Rename Item",
            "Nama baru item:",
            QLineEdit.Normal,
            curr_name
        )
        if ok and new_name.strip() and new_name.strip() != curr_name:
            self.manager.update_item_properties(self.item_id, {"name": new_name.strip()})

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat(ANIMATION_MIME_TYPE):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasFormat(ANIMATION_MIME_TYPE):
            raw = bytes(event.mimeData().data(ANIMATION_MIME_TYPE)).decode("utf-8")
            data = json.loads(raw)
            tpl_id = data.get("template_id")
            if apply_animation_template_to_node(self.manager, self.item_id, tpl_id):
                self.manager.select_item_by_id(self.item_id)
                event.acceptProposedAction()
                return
        super().dropEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self.scene_viewport.current_tool == "text":
            event.ignore()
            return
        if event.button() == Qt.LeftButton:
            self.manager.select_item_by_id(self.item_id)
            if self.node_data.get("type") in ("text", "single_text_pro", "dialog_name", "dialog_text"):
                self._open_inline_text_editor()
            elif self.node_data.get("type") in ("panel", "dialog_box"):
                trigger_panel_double_click(self, self.node_data, self.manager)
            event.accept()

    def _open_inline_text_editor(self):
        if self.inline_editor:
            self.inline_editor.setFocus()
            return
        editor = InlineTextCanvasEditor(self.node_data, self.manager, self.canvas.get_scale(), parent=self)
        editor.setGeometry(self._unrotated_local_rect)
        editor.destroyed.connect(self._on_inline_editor_closed)
        editor.show()
        editor.setFocus()
        self.inline_editor = editor
        self.update()

    def _on_inline_editor_closed(self):
        self.inline_editor = None
        self.update()

    def mousePressEvent(self, event):
        if self.scene_viewport.current_tool == "text":
            event.ignore()
            return

        if event.button() == Qt.LeftButton:
            self.setFocus()
            self._drag_start_snapshot = self.manager.capture_snapshot()
            self.manager.select_item_by_id(self.item_id)
            latest = self.manager.get_item_by_id(self.item_id) or self.node_data
            self._drag_mode = self._hit_test(event.position().toPoint())
            _CANVAS_DRAG["active"] = bool(self._drag_mode)
            self._drag_start_global = event.globalPosition().toPoint()
            self._orig_virtual_rect = QRect(
                int(latest["x"]),
                int(latest["y"]),
                int(latest["width"]),
                int(latest["height"])
            )
            self._orig_rotation = int(latest.get("rotation", 0))

            if self._drag_mode == "rotate":
                center_global = self.mapToGlobal(self.rect().center())
                vec0 = self._drag_start_global - center_global
                self._rotate_start_cursor_angle = math.degrees(math.atan2(vec0.y(), vec0.x()))
                self.update()

            event.accept()

    def mouseMoveEvent(self, event):
        pos = event.position().toPoint()
        self.update_hover_from_global_pos(event.globalPosition().toPoint())
        shift_held = bool(event.modifiers() & Qt.ShiftModifier)

        if not self._drag_mode:
            mode = self._hit_test(pos)
            is_corner_rot = (mode == "rotate" and self.scene_viewport.current_tool != "rotate")
            if is_corner_rot != self._hover_corner_rotate:
                self._hover_corner_rotate = is_corner_rot
                self.update()

            cursor_map = {
                "tl": Qt.SizeFDiagCursor, "br": Qt.SizeFDiagCursor,
                "tr": Qt.SizeBDiagCursor, "bl": Qt.SizeBDiagCursor,
                "tc": Qt.SizeVerCursor, "bc": Qt.SizeVerCursor,
                "ml": Qt.SizeHorCursor, "mr": Qt.SizeHorCursor,
                "rotate": Qt.CrossCursor,
                "move": Qt.SizeAllCursor,
                "text_place": Qt.IBeamCursor,
            }
            self.setCursor(cursor_map.get(mode, Qt.ArrowCursor))
            return

        if self._drag_mode == "rotate":
            center_global = self.mapToGlobal(self.rect().center())
            curr_global = event.globalPosition().toPoint()
            vec_curr = curr_global - center_global
            curr_cursor_angle = math.degrees(math.atan2(vec_curr.y(), vec_curr.x()))
            delta_angle = curr_cursor_angle - self._rotate_start_cursor_angle

            new_local_angle = (self._orig_rotation + delta_angle) % 360

            if shift_held:
                new_local_angle = round(new_local_angle / 15.0) * 15 % 360
            else:
                new_local_angle = round(new_local_angle)

            self.manager.update_item_properties(
                self.item_id,
                {"rotation": int(new_local_angle)},
                record_history=False
            )
            event.accept()
            return

        scale = max(0.05, self.canvas.get_scale())
        delta_screen = event.globalPosition().toPoint() - self._drag_start_global
        dx = round(delta_screen.x() / scale)
        dy = round(delta_screen.y() / scale)

        max_w, max_h = self._get_parent_bounds()
        is_dialog_text = (
            self.node_data.get("type") in ("dialog_name", "dialog_text")
            or self.node_data.get("role") in ("dialog_name", "dialog_text")
        )
        min_w = 30 if is_dialog_text else 40
        min_h = 24 if is_dialog_text else 30

        g = QRect(self._orig_virtual_rect)
        tool = self.scene_viewport.current_tool

        if self._drag_mode == "move" and tool != "scale":
            if shift_held:
                if abs(dx) >= abs(dy):
                    dy = 0
                else:
                    dx = 0

            raw_x = max(0, min(max_w - g.width(), self._orig_virtual_rect.x() + dx))
            raw_y = max(0, min(max_h - g.height(), self._orig_virtual_rect.y() + dy))

            snapped_x, snapped_y, v_guides, h_guides = self.scene_viewport.compute_snap_and_guides(
                self.item_id, raw_x, raw_y, g.width(), g.height(), self.node_data.get("parent_id")
            )
            self.canvas.set_active_guides(v_guides, h_guides)
            g.moveTopLeft(QPoint(snapped_x, snapped_y))

        elif self._drag_mode == "move" and tool == "scale":
            orig_w = max(1, self._orig_virtual_rect.width())
            orig_h = max(1, self._orig_virtual_rect.height())
            ratio = orig_h / float(orig_w)
            dw = dx * 2
            new_w = max(min_w, min(max_w, orig_w + dw))
            new_h = max(min_h, min(max_h, round(new_w * ratio)))
            cx = self._orig_virtual_rect.center().x()
            cy = self._orig_virtual_rect.center().y()
            new_x = max(0, min(max_w - new_w, cx - new_w // 2))
            new_y = max(0, min(max_h - new_h, cy - new_h // 2))

            snapped_rect, v_guides, h_guides = self.scene_viewport.compute_center_scale_snap_and_guides(
                self.item_id,
                QRect(new_x, new_y, new_w, new_h),
                cx,
                cy,
                ratio,
                min_w,
                min_h,
                max_w,
                max_h,
                self.node_data.get("parent_id"),
            )
            self.canvas.set_active_guides(v_guides, h_guides)
            g = snapped_rect

        else:
            raw_left = self._orig_virtual_rect.left()
            raw_right = self._orig_virtual_rect.right() + 1
            raw_top = self._orig_virtual_rect.top()
            raw_bottom = self._orig_virtual_rect.bottom() + 1

            if "l" in self._drag_mode:
                raw_left = max(0, min(raw_right - min_w, raw_left + dx))
            if "r" in self._drag_mode:
                raw_right = min(max_w, max(raw_left + min_w, raw_right + dx))
            if "t" in self._drag_mode:
                raw_top = max(0, min(raw_bottom - min_h, raw_top + dy))
            if "b" in self._drag_mode:
                raw_bottom = min(max_h, max(raw_top + min_h, raw_bottom + dy))

            raw_rect = QRect(raw_left, raw_top, raw_right - raw_left, raw_bottom - raw_top)
            snapped_rect, v_guides, h_guides = self.scene_viewport.compute_resize_snap_and_guides(
                self.item_id,
                raw_rect,
                self._drag_mode,
                min_w,
                min_h,
                max_w,
                max_h,
                self.node_data.get("parent_id"),
            )
            g = snapped_rect

            if shift_held and len(self._drag_mode) == 2:
                orig_w = max(1, self._orig_virtual_rect.width())
                orig_h = max(1, self._orig_virtual_rect.height())
                aspect = orig_h / float(orig_w)
                prop_h = max(min_h, min(max_h - g.top(), round(g.width() * aspect)))
                if "t" in self._drag_mode:
                    new_top = max(0, g.bottom() - prop_h)
                    g.setTop(new_top)
                else:
                    g.setHeight(prop_h)

            self.canvas.set_active_guides(v_guides, h_guides)

        self.manager.update_item_properties(
            self.item_id,
            {"x": g.x(), "y": g.y(), "width": g.width(), "height": g.height()},
            record_history=False
        )
        event.accept()

    def mouseReleaseEvent(self, event):
        _CANVAS_DRAG["active"] = False
        self.canvas.clear_guides()
        if self._drag_mode and self._drag_start_snapshot is not None:
            latest = self.manager.get_item_by_id(self.item_id) or self.node_data
            final_rect = QRect(
                int(latest["x"]),
                int(latest["y"]),
                int(latest["width"]),
                int(latest["height"])
            )
            final_rot = int(latest.get("rotation", 0))
            if final_rect != self._orig_virtual_rect or final_rot != self._orig_rotation:
                self.manager.push_custom_snapshot(self._drag_start_snapshot)
            self._drag_start_snapshot = None
        self._drag_mode = None
        self._hover_corner_rotate = False
        self.update()
        event.accept()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace) and not self.inline_editor:
            self.manager.delete_item(self.item_id)
            event.accept()
        else:
            super().keyPressEvent(event)


class AlignmentGuideOverlay(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._v_lines = []
        self._h_lines = []

    def set_guides(self, v_lines: list[int], h_lines: list[int]):
        if v_lines != self._v_lines or h_lines != self._h_lines:
            self._v_lines = list(v_lines)
            self._h_lines = list(h_lines)
            self.update()

    def clear(self):
        if self._v_lines or self._h_lines:
            self._v_lines.clear()
            self._h_lines.clear()
            self.update()

    def paintEvent(self, event):
        if not self._v_lines and not self._h_lines:
            return
        painter = QPainter(self)
        pen = QPen(QColor("#ffd166"), 1.3, Qt.DotLine)
        painter.setPen(pen)

        for x in self._v_lines:
            painter.drawLine(x, 0, x, self.height())
        for y in self._h_lines:
            painter.drawLine(0, y, self.width(), y)


class BoundedStageSurface(QWidget):
    def __init__(self, item_manager, is_gameplay: bool = False, parent=None):
        super().__init__(parent)
        self.manager = item_manager
        self.is_gameplay = is_gameplay
        self.guide_overlay = None
        if not is_gameplay:
            self.guide_overlay = AlignmentGuideOverlay(self)

    def get_scale(self) -> float:
        return self.width() / float(max(1, self.manager.canvas_width))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.guide_overlay:
            self.guide_overlay.setGeometry(self.rect())
            self.guide_overlay.raise_()

    def set_active_guides(self, v_lines: list[int], h_lines: list[int]):
        if self.guide_overlay:
            self.guide_overlay.raise_()
            self.guide_overlay.set_guides(v_lines, h_lines)

    def clear_guides(self):
        if self.guide_overlay:
            self.guide_overlay.clear()

    def paintEvent(self, event):
        painter = QPainter(self)
        scene = self.manager.scenes.get(self.manager.active_scene_id)
        default_bg = "#141414" if self.is_gameplay else "#181818"
        paint_scene_background(painter, self.rect(), scene, default_bg)

        if self.is_gameplay:
            pen = QPen(QColor("#3fb950"), 2)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(self.rect().adjusted(1, 1, -1, -1))


class SceneViewport(QWidget):
    def __init__(self, item_manager, load_icon_fn=None, parent=None):
        super().__init__(parent)
        self.manager = item_manager
        self.load_icon_fn = load_icon_fn or (lambda _: QIcon())
        self.item_widgets = {}
        self.current_tool = "move"
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setStyleSheet("background-color: #222222;")
        self.setMouseTracking(True)

        self.stage = BoundedStageSurface(self.manager, is_gameplay=False, parent=self)
        self.stage.setMouseTracking(True)

        self.lbl_watermark = QLabel("Layar (1920 × 1080)", self.stage)
        self.lbl_watermark.setAlignment(Qt.AlignCenter)
        self.lbl_watermark.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.lbl_watermark.setStyleSheet(
            "color: #d4d4d4; font-size: 18px; font-weight: 500; background: transparent; border: none;"
        )

        top_overlay = QWidget(self)
        top_overlay.setStyleSheet("background: transparent;")
        to_layout = QHBoxLayout(top_overlay)
        to_layout.setContentsMargins(10, 6, 10, 6)
        to_layout.setSpacing(6)

        lbl_res = QLabel("Resolusi:")
        lbl_res.setStyleSheet("color: #b0b0b0; font-size: 11px; background: transparent;")
        to_layout.addWidget(lbl_res)

        self.res_combo = QComboBox()
        self.res_combo.setStyleSheet("""
            QComboBox {
                background-color: #2d2d30;
                color: #e0e0e0;
                border: 1px solid #454545;
                border-radius: 3px;
                padding: 2px 8px;
                font-size: 11px;
            }
            QComboBox:hover { border: 1px solid #4da6ff; }
            QComboBox QAbstractItemView {
                background-color: #252526;
                color: #e0e0e0;
                selection-background-color: #37373d;
            }
        """)
        for label, w, h in RESOLUTION_PRESETS:
            self.res_combo.addItem(label, (w, h))
        self.res_combo.currentIndexChanged.connect(self._on_res_combo_changed)
        to_layout.addWidget(self.res_combo)

        to_layout.addSpacing(10)

        self.btn_tool_move = self._create_custom_tool_btn(
            icon_key="move",
            fallback_text="Move (V)",
            tooltip="Move Tool (V) — Tahan Shift untuk lurus horizontal/vertikal",
            checkable=True,
            checked=True,
            on_click=lambda: self.set_active_tool("move"),
        )
        to_layout.addWidget(self.btn_tool_move)

        self.btn_tool_text = self._create_custom_tool_btn(
            icon_key="text",
            fallback_text="Text (T)",
            tooltip="Text Tool (T) — Aktifkan lalu klik pada Scene untuk menambah Single Text",
            checkable=True,
            checked=False,
            on_click=lambda: self.set_active_tool("text"),
        )
        to_layout.addWidget(self.btn_tool_text)

        self.btn_tool_rotate = self._create_custom_tool_btn(
            icon_key="rotate",
            fallback_text="Rotate (R)",
            tooltip="Rotate Tool (R) — Atau arahkan ke pinggir sudut luar box (Tahan Shift: kelipatan 15°)",
            checkable=True,
            checked=False,
            on_click=lambda: self.set_active_tool("rotate"),
        )
        to_layout.addWidget(self.btn_tool_rotate)

        self.btn_tool_scale = self._create_custom_tool_btn(
            icon_key="scale",
            fallback_text="Scale (S)",
            tooltip="Scale Size Tool (S) — Snap presisi otomatis + Tahan Shift pada sudut untuk proporsional",
            checkable=True,
            checked=False,
            on_click=lambda: self.set_active_tool("scale"),
        )
        to_layout.addWidget(self.btn_tool_scale)

        top_overlay.adjustSize()
        self._setup_scene_shortcuts()

        app = QApplication.instance()
        if app:
            app.installEventFilter(self)

        self.manager.scene_selected.connect(self._load_scene)
        self.manager.node_added.connect(self._on_node_added)
        self.manager.item_selected.connect(self._on_item_selected)
        self.manager.node_updated.connect(self._on_node_updated)
        self.manager.item_deleted.connect(self._on_item_deleted)
        self.manager.resolution_changed.connect(self._on_resolution_changed)
        self.manager.nodes_reordered.connect(self._on_nodes_reordered)
        self.manager.project_reloaded.connect(self._on_project_reloaded)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.MouseMove and self.isVisible():
            gpos = event.globalPosition().toPoint()
            for w in self.item_widgets.values():
                w.update_hover_from_global_pos(gpos)
        return super().eventFilter(watched, event)

    def _collect_snap_targets(
        self, moving_id: str, parent_id: str
    ) -> tuple[list[int], list[int], float, float]:
        scale = max(0.05, self.stage.get_scale())
        scene = self.manager.scenes.get(self.manager.active_scene_id)
        parent_node = self.manager.get_item_by_id(parent_id) if parent_id else None
        is_inside_box = is_clamping_parent(parent_node)

        target_xs = []
        target_ys = []
        offset_x_screen = 0.0
        offset_y_screen = 0.0

        if is_inside_box:
            bw = int(parent_node.get("width", 400))
            bh = int(parent_node.get("height", 150))
            gx, gy, _, _, _ = compute_global_transform(parent_node, self.manager)
            offset_x_screen = gx * scale
            offset_y_screen = gy * scale
            target_xs.extend([0, bw // 2, bw])
            target_ys.extend([0, bh // 2, bh])

            if scene:
                for n in scene.get("nodes", []):
                    if n["id"] == moving_id or n.get("parent_id") != parent_id:
                        continue
                    if is_empty_dialog_container(n) or not is_node_effectively_visible(n, self.manager):
                        continue
                    nx, ny, nw, nh = int(n["x"]), int(n["y"]), int(n["width"]), int(n["height"])
                    target_xs.extend([nx, nx + nw // 2, nx + nw])
                    target_ys.extend([ny, ny + nh // 2, ny + nh])
        else:
            cw = self.manager.canvas_width
            ch = self.manager.canvas_height
            target_xs.extend([0, cw // 2, cw])
            target_ys.extend([0, ch // 2, ch])

            if scene:
                for n in scene.get("nodes", []):
                    if n["id"] == moving_id or is_empty_dialog_container(n):
                        continue
                    n_parent = self.manager.get_item_by_id(n.get("parent_id"))
                    if is_clamping_parent(n_parent):
                        continue
                    if not is_node_effectively_visible(n, self.manager):
                        continue
                    nx, ny, nw, nh = int(n["x"]), int(n["y"]), int(n["width"]), int(n["height"])
                    target_xs.extend([nx, nx + nw // 2, nx + nw])
                    target_ys.extend([ny, ny + nh // 2, ny + nh])

        return target_xs, target_ys, offset_x_screen, offset_y_screen

    def compute_snap_and_guides(
        self,
        moving_id: str,
        x: int,
        y: int,
        w: int,
        h: int,
        parent_id: str
    ) -> tuple[int, int, list[int], list[int]]:
        scale = max(0.05, self.stage.get_scale())
        snap_thresh = max(5, round(7.0 / scale))
        target_xs, target_ys, offset_x_screen, offset_y_screen = self._collect_snap_targets(moving_id, parent_id)

        snapped_x = x
        best_dx = snap_thresh + 1
        matched_vx = None
        for item_edge, shift in [(x, 0), (x + w // 2, -(w // 2)), (x + w, -w)]:
            for tx in target_xs:
                diff = tx - item_edge
                if abs(diff) <= snap_thresh and abs(diff) < abs(best_dx):
                    best_dx = diff
                    snapped_x = tx + shift
                    matched_vx = tx

        snapped_y = y
        best_dy = snap_thresh + 1
        matched_hy = None
        for item_edge, shift in [(y, 0), (y + h // 2, -(h // 2)), (y + h, -h)]:
            for ty in target_ys:
                diff = ty - item_edge
                if abs(diff) <= snap_thresh and abs(diff) < abs(best_dy):
                    best_dy = diff
                    snapped_y = ty + shift
                    matched_hy = ty

        v_lines = []
        h_lines = []
        final_x_edges = {snapped_x, snapped_x + w // 2, snapped_x + w}
        for tx in target_xs:
            if tx in final_x_edges or tx == matched_vx:
                sx = round(offset_x_screen + tx * scale)
                if sx not in v_lines:
                    v_lines.append(sx)

        final_y_edges = {snapped_y, snapped_y + h // 2, snapped_y + h}
        for ty in target_ys:
            if ty in final_y_edges or ty == matched_hy:
                sy = round(offset_y_screen + ty * scale)
                if sy not in h_lines:
                    h_lines.append(sy)

        return snapped_x, snapped_y, v_lines, h_lines

    def compute_resize_snap_and_guides(
        self,
        moving_id: str,
        raw_rect: QRect,
        drag_mode: str,
        min_w: int,
        min_h: int,
        max_w: int,
        max_h: int,
        parent_id: str,
    ) -> tuple[QRect, list[int], list[int]]:
        scale = max(0.05, self.stage.get_scale())
        snap_thresh = max(5, round(7.0 / scale))
        target_xs, target_ys, offset_x_screen, offset_y_screen = self._collect_snap_targets(moving_id, parent_id)

        left = raw_rect.left()
        right = raw_rect.left() + raw_rect.width()
        top = raw_rect.top()
        bottom = raw_rect.top() + raw_rect.height()

        matched_vx = None
        matched_hy = None

        if "l" in drag_mode:
            best_dx = snap_thresh + 1
            for tx in target_xs:
                if tx <= right - min_w and tx >= 0:
                    diff = tx - left
                    if abs(diff) <= snap_thresh and abs(diff) < abs(best_dx):
                        best_dx = diff
                        left = tx
                        matched_vx = tx
        elif "r" in drag_mode:
            best_dx = snap_thresh + 1
            for tx in target_xs:
                if tx >= left + min_w and tx <= max_w:
                    diff = tx - right
                    if abs(diff) <= snap_thresh and abs(diff) < abs(best_dx):
                        best_dx = diff
                        right = tx
                        matched_vx = tx

        if "t" in drag_mode:
            best_dy = snap_thresh + 1
            for ty in target_ys:
                if ty <= bottom - min_h and ty >= 0:
                    diff = ty - top
                    if abs(diff) <= snap_thresh and abs(diff) < abs(best_dy):
                        best_dy = diff
                        top = ty
                        matched_hy = ty
        elif "b" in drag_mode:
            best_dy = snap_thresh + 1
            for ty in target_ys:
                if ty >= top + min_h and ty <= max_h:
                    diff = ty - bottom
                    if abs(diff) <= snap_thresh and abs(diff) < abs(best_dy):
                        best_dy = diff
                        bottom = ty
                        matched_hy = ty

        final_w = max(min_w, min(max_w - left, right - left))
        final_h = max(min_h, min(max_h - top, bottom - top))
        final_rect = QRect(left, top, final_w, final_h)

        v_lines = []
        h_lines = []
        active_x_edges = set()
        if "l" in drag_mode:
            active_x_edges.add(final_rect.left())
        if "r" in drag_mode:
            active_x_edges.add(final_rect.left() + final_rect.width())
        active_x_edges.add(final_rect.left() + final_rect.width() // 2)

        for tx in target_xs:
            if tx in active_x_edges or tx == matched_vx:
                sx = round(offset_x_screen + tx * scale)
                if sx not in v_lines:
                    v_lines.append(sx)

        active_y_edges = set()
        if "t" in drag_mode:
            active_y_edges.add(final_rect.top())
        if "b" in drag_mode:
            active_y_edges.add(final_rect.top() + final_rect.height())
        active_y_edges.add(final_rect.top() + final_rect.height() // 2)

        for ty in target_ys:
            if ty in active_y_edges or ty == matched_hy:
                sy = round(offset_y_screen + ty * scale)
                if sy not in h_lines:
                    h_lines.append(sy)

        return final_rect, v_lines, h_lines

    def compute_center_scale_snap_and_guides(
        self,
        moving_id: str,
        raw_rect: QRect,
        cx: int,
        cy: int,
        ratio: float,
        min_w: int,
        min_h: int,
        max_w: int,
        max_h: int,
        parent_id: str,
    ) -> tuple[QRect, list[int], list[int]]:
        scale = max(0.05, self.stage.get_scale())
        snap_thresh = max(5, round(7.0 / scale))
        target_xs, target_ys, offset_x_screen, offset_y_screen = self._collect_snap_targets(moving_id, parent_id)

        new_w = raw_rect.width()
        new_h = raw_rect.height()
        left = raw_rect.left()
        right = left + new_w
        top = raw_rect.top()
        bottom = top + new_h

        best_diff = snap_thresh + 1
        snapped_w = None

        for tx in target_xs:
            for edge, candidate_w in [(left, (cx - tx) * 2), (right, (tx - cx) * 2)]:
                diff = abs(tx - edge)
                if diff <= snap_thresh and diff < best_diff and min_w <= candidate_w <= max_w:
                    cand_h = round(candidate_w * ratio)
                    if min_h <= cand_h <= max_h:
                        best_diff = diff
                        snapped_w = candidate_w

        for ty in target_ys:
            for edge, candidate_h in [(top, (cy - ty) * 2), (bottom, (ty - cy) * 2)]:
                diff = abs(ty - edge)
                if diff <= snap_thresh and diff < best_diff and min_h <= candidate_h <= max_h:
                    cand_w = round(candidate_h / max(0.001, ratio))
                    if min_w <= cand_w <= max_w:
                        best_diff = diff
                        snapped_w = cand_w

        if snapped_w is not None:
            new_w = max(min_w, min(max_w, int(snapped_w)))
            new_h = max(min_h, min(max_h, round(new_w * ratio)))

        final_x = max(0, min(max_w - new_w, cx - new_w // 2))
        final_y = max(0, min(max_h - new_h, cy - new_h // 2))
        final_rect = QRect(final_x, final_y, new_w, new_h)

        v_lines = []
        h_lines = []
        final_x_edges = {final_x, final_x + new_w}
        for tx in target_xs:
            if tx in final_x_edges:
                sx = round(offset_x_screen + tx * scale)
                if sx not in v_lines:
                    v_lines.append(sx)

        final_y_edges = {final_y, final_y + new_h}
        for ty in target_ys:
            if ty in final_y_edges:
                sy = round(offset_y_screen + ty * scale)
                if sy not in h_lines:
                    h_lines.append(sy)

        return final_rect, v_lines, h_lines

    def _create_custom_tool_btn(
        self,
        icon_key: str,
        fallback_text: str,
        tooltip: str,
        checkable: bool,
        checked: bool,
        on_click
    ) -> QPushButton:
        btn = QPushButton()
        btn.setCheckable(checkable)
        btn.setChecked(checked)
        btn.setToolTip(tooltip)

        icon = self.load_icon_fn(icon_key)
        if not icon.isNull():
            btn.setIcon(icon)
            btn.setIconSize(QSize(15, 15))
            btn.setFixedSize(28, 26)
        else:
            btn.setText(fallback_text)

        btn.setStyleSheet("""
            QPushButton {
                background-color: #2d2d30;
                color: #d4d4d4;
                border: 1px solid #454545;
                border-radius: 3px;
                padding: 3px 6px;
                font-size: 11px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #38383c;
                border: 1px solid #4da6ff;
            }
            QPushButton:checked {
                background-color: #264f78;
                color: #ffffff;
                border: 1px solid #4da6ff;
            }
        """)
        btn.clicked.connect(on_click)
        return btn

    def _is_typing_in_input(self) -> bool:
        focus_w = QApplication.focusWidget()
        return isinstance(focus_w, (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox))

    def _setup_scene_shortcuts(self):
        sc_delete = QShortcut(QKeySequence(Qt.Key_Delete), self)
        sc_delete.setContext(Qt.ApplicationShortcut)
        sc_delete.activated.connect(self._on_global_delete_shortcut)

        sc_v = QShortcut(QKeySequence("V"), self)
        sc_v.setContext(Qt.ApplicationShortcut)
        sc_v.activated.connect(lambda: not self._is_typing_in_input() and self.set_active_tool("move"))

        sc_t = QShortcut(QKeySequence("T"), self)
        sc_t.setContext(Qt.ApplicationShortcut)
        sc_t.activated.connect(lambda: not self._is_typing_in_input() and self.set_active_tool("text"))

        sc_r = QShortcut(QKeySequence("R"), self)
        sc_r.setContext(Qt.ApplicationShortcut)
        sc_r.activated.connect(lambda: not self._is_typing_in_input() and self.set_active_tool("rotate"))

        sc_s = QShortcut(QKeySequence("S"), self)
        sc_s.setContext(Qt.ApplicationShortcut)
        sc_s.activated.connect(lambda: not self._is_typing_in_input() and self.set_active_tool("scale"))

    def set_active_tool(self, tool_name: str):
        self.current_tool = tool_name
        self.btn_tool_move.setChecked(tool_name == "move")
        self.btn_tool_text.setChecked(tool_name == "text")
        self.btn_tool_rotate.setChecked(tool_name == "rotate")
        self.btn_tool_scale.setChecked(tool_name == "scale")

        if tool_name == "text":
            self.stage.setCursor(Qt.IBeamCursor)
        else:
            self.stage.setCursor(Qt.ArrowCursor)

        for w in self.item_widgets.values():
            w.update()

    def _on_global_delete_shortcut(self):
        if self._is_typing_in_input():
            return
        if self.manager.selected_item_id:
            self.manager.delete_item(self.manager.selected_item_id)

    def _on_project_reloaded(self):
        scene = self.manager.scenes.get(self.manager.active_scene_id)
        if scene:
            self._update_watermark_text()
            has_bg_img = bool(scene.get("bg_image_path"))
            self.lbl_watermark.setVisible(len(scene.get("nodes", [])) == 0 and not has_bg_img)
            for node in compute_draw_order(scene):
                w = self.item_widgets.get(node["id"])
                if w:
                    w.node_data = node
                    w.sync_from_data()
                    w.update()
        if self.manager.selected_item_id in self.item_widgets:
            self.item_widgets[self.manager.selected_item_id].set_selected(True)
        self.stage.update()

    def _on_res_combo_changed(self, idx: int):
        data = self.res_combo.itemData(idx)
        if data:
            w, h = data
            if (w, h) != (self.manager.canvas_width, self.manager.canvas_height):
                self.manager.set_resolution(w, h)

    def _on_resolution_changed(self, w: int, h: int):
        for i in range(self.res_combo.count()):
            if self.res_combo.itemData(i) == (w, h):
                self.res_combo.blockSignals(True)
                self.res_combo.setCurrentIndex(i)
                self.res_combo.blockSignals(False)
                break

        self._update_watermark_text()
        self._fit_stage()

    def _update_watermark_text(self):
        scene = self.manager.scenes.get(self.manager.active_scene_id)
        scene_name = scene["name"] if scene else "Layar"
        self.lbl_watermark.setText(f"{scene_name}\n({self.manager.canvas_width} × {self.manager.canvas_height})")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_stage()

    def _fit_stage(self):
        top_margin = 42
        side_margin = 24
        avail_w = max(160, self.width() - side_margin * 2)
        avail_h = max(90, self.height() - top_margin - side_margin)

        target_ratio = self.manager.canvas_width / float(max(1, self.manager.canvas_height))
        if avail_w / avail_h > target_ratio:
            stage_h = avail_h
            stage_w = round(stage_h * target_ratio)
        else:
            stage_w = avail_w
            stage_h = round(stage_w / target_ratio)

        x = (self.width() - stage_w) // 2
        y = top_margin + (avail_h - stage_h) // 2
        self.stage.setGeometry(x, y, stage_w, stage_h)
        self.lbl_watermark.setGeometry(0, 0, stage_w, stage_h)
        self.stage.update()

        scene = self.manager.scenes.get(self.manager.active_scene_id)
        if scene:
            for node in compute_draw_order(scene):
                w = self.item_widgets.get(node["id"])
                if w:
                    w.sync_from_data()

    def _clear_widgets(self):
        for w in list(self.item_widgets.values()):
            w.hide()
            w.setParent(None)
            w.deleteLater()
        self.item_widgets.clear()

    def _load_scene(self, scene_id: str):
        self._clear_widgets()
        if not scene_id:
            self.lbl_watermark.setText("Tidak ada Scene aktif")
            self.lbl_watermark.show()
            self.stage.update()
            return

        scene = self.manager.scenes.get(scene_id)
        if not scene:
            return

        self._update_watermark_text()
        has_bg_img = bool(scene.get("bg_image_path"))
        self.lbl_watermark.setVisible(len(scene["nodes"]) == 0 and not has_bg_img)
        self.stage.update()

        for node in compute_draw_order(scene):
            self._spawn_widget(node)

    def _on_nodes_reordered(self, scene_id: str):
        if scene_id == self.manager.active_scene_id:
            self._load_scene(scene_id)
            if self.manager.selected_item_id in self.item_widgets:
                self.item_widgets[self.manager.selected_item_id].set_selected(True)

    def _spawn_widget(self, node_data: dict):
        if is_empty_dialog_container(node_data):
            return None
        self.lbl_watermark.hide()
        w = EditableCanvasItem(node_data, self.manager, self.stage, self, parent=self.stage)
        if is_node_effectively_visible(node_data, self.manager):
            w.show()
            w.raise_()
        else:
            w.hide()
        self.item_widgets[node_data["id"]] = w
        return w

    def _on_node_added(self, scene_id: str, node_data: dict):
        if scene_id == self.manager.active_scene_id:
            self._load_scene(scene_id)
            self._on_item_selected(node_data)

    def _on_item_selected(self, item_data: dict):
        selected_id = item_data.get("id")
        for n_id, w in self.item_widgets.items():
            w.set_selected(n_id == selected_id)

    def _sync_node_and_descendants(self, node_id: str):
        w = self.item_widgets.get(node_id)
        if w:
            latest = self.manager.get_item_by_id(node_id)
            if latest:
                w.node_data = latest
            is_vis = is_node_effectively_visible(w.node_data, self.manager)
            w.setVisible(is_vis)
            if is_vis:
                w.sync_from_data()
                w.update()

        scene = self.manager.scenes.get(self.manager.active_scene_id)
        if not scene:
            return
        for n in scene.get("nodes", []):
            if n.get("parent_id") == node_id:
                self._sync_node_and_descendants(n["id"])

    def _on_node_updated(self, item_data: dict):
        if item_data.get("type") == "scene" and item_data.get("id") == self.manager.active_scene_id:
            self._update_watermark_text()
            has_bg_img = bool(item_data.get("bg_image_path"))
            self.lbl_watermark.setVisible(len(item_data.get("nodes", [])) == 0 and not has_bg_img)
            for node in compute_draw_order(item_data):
                self._sync_node_and_descendants(node["id"])
            self.stage.update()
            return

        node_id = item_data.get("id")
        if node_id:
            self._sync_node_and_descendants(node_id)
            self.stage.update()

    def _on_item_deleted(self, item_id: str, item_type: str):
        if item_id in self.item_widgets:
            w = self.item_widgets.pop(item_id)
            w.hide()
            w.setParent(None)
            w.deleteLater()

        self.setFocus()

        scene = self.manager.scenes.get(self.manager.active_scene_id)
        if scene and len(scene["nodes"]) == 0 and not scene.get("bg_image_path"):
            self._update_watermark_text()
            self.lbl_watermark.show()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setFocus()

            if self.current_tool == "text" and self.manager.active_scene_id:
                stage_pos = self.stage.mapFrom(self, event.position().toPoint())
                if self.stage.rect().contains(stage_pos):
                    scale = max(0.05, self.stage.get_scale())
                    vx = round(stage_pos.x() / scale)
                    vy = round(stage_pos.y() / scale)

                    est_w = max(140, round(self.manager.canvas_width * 0.28))
                    est_h = max(48, round(self.manager.canvas_height * 0.08))
                    target_x = max(0, min(self.manager.canvas_width - est_w, vx - est_w // 2))
                    target_y = max(0, min(self.manager.canvas_height - est_h, vy - est_h // 2))

                    self.manager.add_item("single_text", initial_props={"x": target_x, "y": target_y})
                    self.set_active_tool("move")
                    event.accept()
                    return

            if self.manager.active_scene_id:
                self.manager.select_item_by_id(self.manager.active_scene_id)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and self.manager.active_scene_id:
            scene = self.manager.scenes.get(self.manager.active_scene_id)
            if scene:
                self.manager.select_item_by_id(scene["id"])
                renamer = InlineSceneRenameEditor(scene, self.manager, parent=self.stage)
                rw, rh = min(320, self.stage.width() - 20), 40
                renamer.setGeometry((self.stage.width() - rw) // 2, (self.stage.height() - rh) // 2, rw, rh)
                renamer.show()
                renamer.setFocus()
                event.accept()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace) and self.manager.selected_item_id:
            self.manager.delete_item(self.manager.selected_item_id)
            event.accept()
            return
        super().keyPressEvent(event)


class GameplayStageItem(QWidget):
    """Item pada GameplayViewport dengan dukungan rotasi, typewriter, hover Text Pro, & tombol kontrol Dialog Box."""

    def __init__(
        self,
        node_data: dict,
        scale: float,
        unrotated_rect: QRect,
        global_angle: float,
        on_dialog_control=None,
        auto_enabled: bool = False,
        parent=None
    ):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_Hover, True)
        self.setMouseTracking(True)
        self.node_data = node_data
        self.scale = scale
        self._unrotated_local_rect = unrotated_rect
        self._global_angle = global_angle
        self._is_hovered = False

        self._full_text = str(node_data.get("text", ""))
        self._visible_chars = len(self._full_text)
        self._timer = None
        self._anim_player = AnimationRuntimePlayer(self, node_data, scale=scale)

        self.dialog_control_bar = None
        if is_visual_dialog_box(node_data):
            self.dialog_control_bar = DialogControlBarWidget(
                interactive=True,
                action_callback=on_dialog_control,
                parent=self,
            )
            self.dialog_control_bar.set_auto_active(auto_enabled)
            self.dialog_control_bar.sync_from_node(node_data, self._unrotated_local_rect, scale)

    def _to_unrotated_local(self, pos: QPoint) -> QPoint:
        if self._global_angle == 0:
            return pos
        c = QPointF(self._unrotated_local_rect.center())
        t = QTransform()
        t.translate(c.x(), c.y())
        t.rotate(-self._global_angle)
        t.translate(-c.x(), -c.y())
        return t.map(QPointF(pos)).toPoint()

    def update_hover_from_global_pos(self, global_pos: QPoint):
        if not self.isVisible():
            self._set_hovered(False)
            return
        local_widget_pos = self.mapFromGlobal(global_pos)
        local_box_pos = self._to_unrotated_local(local_widget_pos)
        self._set_hovered(self._unrotated_local_rect.contains(local_box_pos))

    def _set_hovered(self, state: bool):
        is_pro = is_text_pro_type(self.node_data.get("type", ""))
        new_state = bool(state and is_pro)
        if new_state != self._is_hovered:
            self._is_hovered = new_state
            if new_state and self.node_data.get("hover_enabled", True):
                self.setCursor(Qt.PointingHandCursor)
            else:
                self.unsetCursor()
            self.update()
            self.repaint()

    def enterEvent(self, event):
        self._set_hovered(True)
        super().enterEvent(event)

    def mouseMoveEvent(self, event):
        self.update_hover_from_global_pos(event.globalPosition().toPoint())
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._set_hovered(False)
        super().leaveEvent(event)

    def start_animations(self):
        node_type = self.node_data.get("type")
        typewriter_enabled = bool(self.node_data.get("typewriter", True))

        if node_type in ("dialog_text", "text", "single_text_pro") and typewriter_enabled and len(self._full_text) > 0:
            self._visible_chars = 0
            interval_ms = max(5, int(self.node_data.get("type_speed", 30)))
            self._timer = QTimer(self)
            self._timer.setInterval(interval_ms)
            self._timer.timeout.connect(self._on_type_tick)
            self._timer.start()

        self._anim_player.start()

    def _is_player_animating(self) -> bool:
        if self._anim_player is None:
            return False
        for attr in ("is_running", "is_active", "_running", "_active"):
            val = getattr(self._anim_player, attr, None)
            if callable(val):
                try:
                    if val() is True:
                        return True
                except TypeError:
                    pass
            elif isinstance(val, bool) and val:
                return True
        for tmr in self._anim_player.findChildren(QTimer) if isinstance(self._anim_player, QWidget) else []:
            if tmr.isActive():
                return True
        for attr_name in dir(self._anim_player):
            val = getattr(self._anim_player, attr_name, None)
            if isinstance(val, QTimer) and val.isActive():
                return True
            if isinstance(val, (list, tuple)):
                for sub in val:
                    if hasattr(sub, "isActive") and sub.isActive():
                        return True
                    if hasattr(sub, "state") and callable(sub.state):
                        try:
                            if int(sub.state()) != 0:
                                return True
                        except Exception:
                            pass
        return False

    def is_typing(self) -> bool:
        return (self._timer is not None and self._timer.isActive()) or self._is_player_animating()

    def finish_typing(self):
        if self._timer and self._timer.isActive():
            self._timer.stop()
        self._visible_chars = len(self._full_text)
        self._anim_player.finish_all()
        self.update()
        self.repaint()

    def _on_type_tick(self):
        if self._visible_chars < len(self._full_text):
            self._visible_chars += 1
            self.update()
        else:
            if self._timer:
                self._timer.stop()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        draw_rect = self._unrotated_local_rect
        node_type = self.node_data.get("type")

        if is_text_pro_type(node_type):
            painter.fillRect(draw_rect, QColor(0, 0, 0, 1))

        if node_type == "panel":
            paint_panel_with_rotation(painter, draw_rect, self.node_data, self.scale, angle_override=self._global_angle)
        elif is_visual_dialog_box(self.node_data):
            paint_dialog_box(painter, draw_rect, self.node_data, self.scale, angle_override=self._global_angle)
        elif is_text_pro_type(node_type):
            render_data = dict(self.node_data)
            if node_type in ("dialog_text", "single_text_pro"):
                render_data["text"] = self._full_text[:self._visible_chars]
            paint_text_pro_item(
                painter,
                draw_rect,
                render_data,
                self.scale,
                is_hovered=self._is_hovered,
                hide_text=False,
                angle_override=self._global_angle,
            )
        elif node_type == "text":
            render_data = dict(self.node_data)
            render_data["text"] = self._full_text[:self._visible_chars]
            paint_text_item(painter, draw_rect, render_data, self.scale, hide_text=False, angle_override=self._global_angle)


class GameplayViewport(QWidget):
    def __init__(self, item_manager, parent=None):
        super().__init__(parent)
        self.manager = item_manager
        self._gameplay_items = []
        self._auto_advance_enabled = False
        self._auto_wait_elapsed_ms = 0
        self.setFocusPolicy(Qt.StrongFocus)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setStyleSheet("background-color: #161616;")
        self.setMouseTracking(True)

        self.stage = BoundedStageSurface(self.manager, is_gameplay=True, parent=self)
        self.stage.setMouseTracking(True)

        self.lbl_info = QLabel("", self)
        self.lbl_info.setStyleSheet(
            "color: #8fbc8f; background-color: rgba(20, 20, 20, 190); "
            "padding: 3px 8px; border-radius: 3px; font-size: 11px;"
        )
        self.lbl_info.move(10, 8)

        # Timer Auto-Advance untuk Dialog Box
        self._auto_timer = QTimer(self)
        self._auto_timer.setInterval(120)
        self._auto_timer.timeout.connect(self._on_auto_tick)

        app = QApplication.instance()
        if app:
            app.installEventFilter(self)

        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(120)
        self._refresh_timer.timeout.connect(self._refresh)

        self.manager.resolution_changed.connect(lambda w, h: self._refresh())
        self.manager.scene_selected.connect(lambda _: self._refresh())
        self.manager.node_added.connect(lambda *_: self._refresh())
        self.manager.node_updated.connect(self._on_manager_node_updated)
        self.manager.item_deleted.connect(lambda *_: self._refresh())
        self.manager.nodes_reordered.connect(lambda _: self._refresh())
        self.manager.project_reloaded.connect(self._refresh)

    def _find_timeline_controller(self):
        """Mencari panel Sequence/Timeline pada window induk untuk navigasi Prev/Next/Auto."""
        win = self.window()
        if not win:
            return None
        for attr in ("timeline_panel", "sequence_panel", "dialog_timeline"):
            ctrl = getattr(win, attr, None)
            if ctrl is not None:
                return ctrl
        for w in win.findChildren(QWidget):
            if hasattr(w, "step_forward") or hasattr(w, "handle_gameplay_click"):
                return w
        return None

    def _get_active_auto_delay_ms(self) -> int:
        scene = self.manager.scenes.get(self.manager.active_scene_id)
        if not scene:
            return 1800
        for node in scene.get("nodes", []):
            if is_visual_dialog_box(node) and is_node_effectively_visible(node, self.manager):
                controls = node.get("controls") or {}
                auto_cfg = controls.get("auto") if isinstance(controls.get("auto"), dict) else {}
                return max(300, int(auto_cfg.get("delay_ms", node.get("auto_delay_ms", 1800))))
        return 1800

    def _set_auto_advance(self, enabled: bool):
        self._auto_advance_enabled = bool(enabled)
        self._auto_wait_elapsed_ms = 0
        if self._auto_advance_enabled:
            self._auto_timer.start()
        else:
            self._auto_timer.stop()

        for item in self._gameplay_items:
            if item.dialog_control_bar:
                item.dialog_control_bar.set_auto_active(self._auto_advance_enabled)

    def _on_auto_tick(self):
        if not self.isVisible() or not self._auto_advance_enabled:
            self._auto_timer.stop()
            return
        if self.is_animating():
            self._auto_wait_elapsed_ms = 0
            return

        self._auto_wait_elapsed_ms += self._auto_timer.interval()
        if self._auto_wait_elapsed_ms >= self._get_active_auto_delay_ms():
            self._auto_wait_elapsed_ms = 0
            if not self._advance_dialog_step():
                self._set_auto_advance(False)

    def _advance_dialog_step(self) -> bool:
        if self._complete_all_typewriters():
            return True
        ctrl = self._find_timeline_controller()
        if ctrl:
            if hasattr(ctrl, "step_forward"):
                res = ctrl.step_forward()
                return True if res is None else bool(res)
            if hasattr(ctrl, "handle_gameplay_click"):
                res = ctrl.handle_gameplay_click(self)
                return True if res is None else bool(res)
        return False

    def _rewind_dialog_step(self) -> bool:
        ctrl = self._find_timeline_controller()
        if ctrl:
            for method_name in ("step_backward", "prev_step", "go_previous"):
                fn = getattr(ctrl, method_name, None)
                if callable(fn):
                    res = fn()
                    return True if res is None else bool(res)
        return False

    def _get_save_slot_path(self) -> str:
        assets_dir = getattr(self.manager, "current_assets_dir", os.getcwd())
        os.makedirs(assets_dir, exist_ok=True)
        return os.path.join(assets_dir, "quicksave_slot_1.json")

    def _save_gameplay_state(self):
        ctrl = self._find_timeline_controller()
        step_idx = None
        if ctrl:
            for attr in ("current_step_index", "active_step_index", "_current_index", "current_index"):
                val = getattr(ctrl, attr, None)
                if isinstance(val, int):
                    step_idx = val
                    break

        payload = {
            "active_scene_id": self.manager.active_scene_id,
            "selected_item_id": self.manager.selected_item_id,
            "timeline_step_index": step_idx,
            "scenes": copy.deepcopy(self.manager.scenes),
        }
        save_path = self._get_save_slot_path()
        try:
            with open(save_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
            self.lbl_info.setText(f"Gameplay Output: {self.manager.canvas_width} × {self.manager.canvas_height}  |  Saved!")
            self.lbl_info.adjustSize()
        except OSError as exc:
            QMessageBox.warning(self, "Save Gagal", f"Gagal menyimpan state:\n{exc}")

    def _load_gameplay_state(self):
        save_path = self._get_save_slot_path()
        if not os.path.isfile(save_path):
            QMessageBox.information(self, "Load", "Belum ada data Save pada slot ini.")
            return
        try:
            with open(save_path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            if isinstance(payload.get("scenes"), dict):
                self.manager.scenes = copy.deepcopy(payload["scenes"])
            active_id = payload.get("active_scene_id")
            if active_id and active_id in self.manager.scenes:
                self.manager.select_item_by_id(active_id)

            step_idx = payload.get("timeline_step_index")
            ctrl = self._find_timeline_controller()
            if ctrl and isinstance(step_idx, int):
                for method_name in ("jump_to_step", "go_to_step", "select_step"):
                    fn = getattr(ctrl, method_name, None)
                    if callable(fn):
                        fn(step_idx)
                        break

            self._refresh()
            self.lbl_info.setText(f"Gameplay Output: {self.manager.canvas_width} × {self.manager.canvas_height}  |  Loaded!")
            self.lbl_info.adjustSize()
        except Exception as exc:
            QMessageBox.warning(self, "Load Gagal", f"Gagal memuat state:\n{exc}")

    def handle_dialog_control_action(self, action_key: str):
        self._auto_wait_elapsed_ms = 0
        if action_key == "auto":
            self._set_auto_advance(not self._auto_advance_enabled)
        elif action_key == "prev":
            self._set_auto_advance(False)
            self._rewind_dialog_step()
        elif action_key == "next":
            self._advance_dialog_step()
        elif action_key == "save":
            self._save_gameplay_state()
        elif action_key == "load":
            self._set_auto_advance(False)
            self._load_gameplay_state()

    def _on_manager_node_updated(self, *_args):
        if not self.isVisible():
            return
        if _CANVAS_DRAG["active"]:
            self._refresh_timer.start()
            return
        self._refresh()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.MouseMove and self.isVisible():
            gpos = event.globalPosition().toPoint()
            for item in self._gameplay_items:
                item.update_hover_from_global_pos(gpos)
        return super().eventFilter(watched, event)

    def showEvent(self, event):
        super().showEvent(event)
        self._refresh()
        self.setFocus()

    def hideEvent(self, event):
        self._set_auto_advance(False)
        super().hideEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._refresh()

    def is_animating(self) -> bool:
        return any(item.is_typing() for item in self._gameplay_items)

    def finish_animation(self) -> bool:
        return self._complete_all_typewriters()

    def _complete_all_typewriters(self) -> bool:
        had_typing = False
        for item in self._gameplay_items:
            if item.is_typing():
                item.finish_typing()
                had_typing = True
        return had_typing

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.setFocus()
            if self._complete_all_typewriters():
                event.accept()
                return
        super().mousePressEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            if self._complete_all_typewriters():
                event.accept()
                return
        super().keyPressEvent(event)

    def _refresh(self):
        w_res = self.manager.canvas_width
        h_res = self.manager.canvas_height
        self.lbl_info.setText(f"Gameplay Output: {w_res} × {h_res}")
        self.lbl_info.adjustSize()

        top_margin = 36
        side_margin = 24
        avail_w = max(160, self.width() - side_margin * 2)
        avail_h = max(90, self.height() - top_margin - side_margin)

        target_ratio = w_res / float(max(1, h_res))
        if avail_w / avail_h > target_ratio:
            stage_h = avail_h
            stage_w = round(stage_h * target_ratio)
        else:
            stage_w = avail_w
            stage_h = round(stage_w / target_ratio)

        x = (self.width() - stage_w) // 2
        y = top_margin + (avail_h - stage_h) // 2
        self.stage.setGeometry(x, y, stage_w, stage_h)
        self.stage.repaint()
        self._render_gameplay_children()

    def _render_gameplay_children(self):
        for item in list(self._gameplay_items):
            if item.is_typing():
                item.finish_typing()
        self._gameplay_items.clear()

        for child in reversed(self.stage.findChildren(QWidget)):
            if isinstance(child, AlignmentGuideOverlay):
                continue
            child.hide()
            child.setParent(None)
            child.deleteLater()

        scene = self.manager.scenes.get(self.manager.active_scene_id)
        if not scene:
            return

        scale = self.stage.get_scale()
        for node in compute_draw_order(scene):
            if is_empty_dialog_container(node) or not is_node_effectively_visible(node, self.manager):
                continue

            gx, gy, gw, gh, g_angle = compute_global_transform(node, self.manager)
            sw = max(10, round(gw * scale))
            sh = max(10, round(gh * scale))
            scx = (gx + gw * 0.5) * scale
            scy = (gy + gh * 0.5) * scale

            bbox = compute_rotated_bounding_box(scx, scy, sw, sh, g_angle, pad=0)
            unrotated_local = QRect(
                (bbox.width() - sw) // 2,
                (bbox.height() - sh) // 2,
                sw,
                sh
            )

            item_w = GameplayStageItem(
                node,
                scale,
                unrotated_local,
                g_angle,
                on_dialog_control=self.handle_dialog_control_action,
                auto_enabled=self._auto_advance_enabled,
                parent=self.stage,
            )
            item_w.setGeometry(bbox)
            item_w.show()
            item_w.raise_()
            item_w.start_animations()
            self._gameplay_items.append(item_w)