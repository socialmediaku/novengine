# /components/panels/timeline_panel.py
import os
import copy
import uuid
from PySide6.QtCore import Qt, QTimer, Signal, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QWidget, QListWidgetItem, QSizePolicy, QStyle, QGraphicsOpacityEffect
)

from components.panels.ui.timeline_panel_ui import setup_timeline_panel_ui


class SceneTransitionCurtain(QWidget):
    """Tirai hitam halus untuk transisi perpindahan antar-Scene tanpa bocor frame lama."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, False)
        self.setStyleSheet("background-color: #000000;")

        self._opacity = QGraphicsOpacityEffect(self)
        self._opacity.setOpacity(0.0)
        self.setGraphicsEffect(self._opacity)

        self._anim = QPropertyAnimation(self._opacity, b"opacity", self)
        self._anim.finished.connect(self._on_anim_finished)

        self._mid_callback = None
        self._fade_out_ms = 190
        self._phase = "idle"
        self.hide()

    def play_dip_transition(self, on_black_callback, fade_in_ms: int = 120, fade_out_ms: int = 190):
        """Fade ke hitam -> jalankan pergantian scene saat tertutup penuh -> fade-out mulus."""
        self._anim.stop()
        self._mid_callback = on_black_callback
        self._fade_out_ms = fade_out_ms
        self._phase = "fade_in"

        if self.parentWidget():
            self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.show()

        self._anim.setDuration(fade_in_ms)
        self._anim.setEasingCurve(QEasingCurve.InOutQuad)
        self._anim.setStartValue(self._opacity.opacity())
        self._anim.setEndValue(1.0)
        self._anim.start()

    def _on_anim_finished(self):
        if self._phase == "fade_in":
            self._phase = "hold"
            self.repaint()
            if callable(self._mid_callback):
                cb = self._mid_callback
                self._mid_callback = None
                cb()

            # Beri 1 frame (25ms) agar Scene baru selesai ter-render di balik layar hitam
            QTimer.singleShot(25, self._start_fade_out)

        elif self._phase == "fade_out":
            self._phase = "idle"
            self._opacity.setOpacity(0.0)
            self.hide()

    def _start_fade_out(self):
        self._phase = "fade_out"
        self._anim.setDuration(self._fade_out_ms)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.start()

    def cancel(self):
        self._anim.stop()
        self._mid_callback = None
        self._phase = "idle"
        self._opacity.setOpacity(0.0)
        self.hide()


class TimelinePanel(QWidget):
    """
    Timeline Panel untuk NOV Engine:
    - Menyatukan seluruh urutan (sequence) Scene yang ada di project (Scene 1 -> Scene 2 -> dst.).
    - Membawa seluruh isi `dialog_sequence` di dalam tiap Scene secara terurut.
    - Jika seluruh dialog di Scene 1 sudah selesai, otomatis melakukan transisi halus
      ke Scene 2 dan menjalankan dialog pertama hingga terakhir di Scene 2.
    """

    timeline_scene_activated = Signal(dict)
    timeline_step_activated = Signal(str, dict)
    timeline_updated = Signal(list)
    timeline_finished = Signal()

    def __init__(
        self,
        item_manager,
        dialog_panel=None,
        gameplay_viewport=None,
        load_pixmap_fn=None,
        load_icon_fn=None,
        parent=None,
    ):
        super().__init__(parent)
        self.manager = item_manager
        self.dialog_panel = dialog_panel
        self.gameplay_viewport = gameplay_viewport
        self.load_pixmap = load_pixmap_fn
        self.load_icon = load_icon_fn

        self._active_scene_index: int = -1
        self._active_dialog_index: int = -1
        self._internal_sync: bool = False
        self._is_transitioning: bool = False
        self._curtain: SceneTransitionCurtain | None = None

        if self.gameplay_viewport is not None:
            self.set_gameplay_viewport(self.gameplay_viewport)

        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        setup_timeline_panel_ui(self)
        self._bind_ui_events()
        self._connect_signals()
        self.refresh_timeline_view()

    def set_gameplay_viewport(self, gameplay_viewport: QWidget):
        """Memasang tirai transisi halus pada GameplayViewport."""
        self.gameplay_viewport = gameplay_viewport
        if self.gameplay_viewport is not None:
            self._curtain = SceneTransitionCurtain(self.gameplay_viewport)
            self.gameplay_viewport.installEventFilter(self)

    def eventFilter(self, obj, event):
        if obj is self.gameplay_viewport and event.type() == event.Type.Resize:
            if self._curtain is not None and self._curtain.isVisible():
                self._curtain.setGeometry(self.gameplay_viewport.rect())
        return super().eventFilter(obj, event)

    def set_dialog_panel(self, dialog_panel):
        """Menghubungkan TimelinePanel dengan instance DialogPanel jika diinisialisasi terpisah."""
        self.dialog_panel = dialog_panel
        if self.dialog_panel is not None and hasattr(self.dialog_panel, "sequence_updated"):
            self.dialog_panel.sequence_updated.connect(lambda _sid, _seq: self.refresh_timeline_view())
        self.refresh_timeline_view()

    def _bind_ui_events(self):
        self.btn_move_up.clicked.connect(self.move_selected_scene_up)
        self.btn_move_down.clicked.connect(self.move_selected_scene_down)
        self.btn_sync_timeline.clicked.connect(self.sync_all_scenes_timeline)
        self.btn_prev_entry.clicked.connect(self.step_backward)
        self.btn_next_entry.clicked.connect(self.step_forward)
        self.btn_reset_timeline.clicked.connect(self.reset_timeline)

        self.scene_list.itemClicked.connect(self._on_scene_item_clicked)
        self.scene_list.itemDoubleClicked.connect(self._on_scene_item_double_clicked)
        self.scene_list.model().rowsMoved.connect(self._on_rows_reordered_by_drag)

    def _connect_signals(self):
        # Debounce: node_updated dikirim pada SETIAP mouse-move saat drag.
        self._node_updated_timer = QTimer(self)
        self._node_updated_timer.setSingleShot(True)
        self._node_updated_timer.setInterval(200)
        self._node_updated_timer.timeout.connect(self._flush_node_updated)

        self.manager.scene_created.connect(lambda _: self.refresh_timeline_view())
        self.manager.scene_selected.connect(self._on_manager_scene_selected)
        if hasattr(self.manager, "scene_renamed"):
            self.manager.scene_renamed.connect(lambda _o, _n: self.refresh_timeline_view())
        self.manager.node_added.connect(self._on_hierarchy_changed)
        self.manager.node_updated.connect(self._on_node_updated_debounced)
        self.manager.item_deleted.connect(self._on_hierarchy_changed)
        self.manager.nodes_reordered.connect(lambda _: self.refresh_timeline_view())
        if hasattr(self.manager, "project_reloaded"):
            self.manager.project_reloaded.connect(self.refresh_timeline_view)
        if self.dialog_panel is not None and hasattr(self.dialog_panel, "sequence_updated"):
            self.dialog_panel.sequence_updated.connect(lambda _sid, _seq: self.refresh_timeline_view())

    def _get_descendant_ids(self, nodes: list[dict], root_id: str) -> list[str]:
        descendants = []
        visited = {root_id}
        added = True
        while added:
            added = False
            for n in nodes:
                nid = n.get("id")
                if n.get("parent_id") in visited and nid not in visited:
                    visited.add(nid)
                    descendants.append(nid)
                    added = True
        return descendants

    def _collect_dialog_bundle_from_scene(self, scene: dict, dialog_box_id: str) -> dict | None:
        nodes = scene.get("nodes", [])
        box_node = next((n for n in nodes if n.get("id") == dialog_box_id), None)
        if not box_node:
            return None

        descendant_set = set(self._get_descendant_ids(nodes, dialog_box_id))
        ordered_children = [
            copy.deepcopy(n)
            for n in nodes
            if n.get("id") in descendant_set
        ]

        speaker_name = ""
        dialog_text = ""
        text_animations = []
        attached_images = []

        for child in ordered_children:
            ctype = child.get("type", "")
            if ctype == "dialog_name" and not speaker_name:
                speaker_name = child.get("text", "")
            elif ctype in ("dialog_text", "single_text_pro", "single_text") and not dialog_text:
                dialog_text = child.get("text", "")

            anim = child.get("animation") or child.get("text_animation") or child.get("anim_type")
            if anim and str(anim).lower() != "none":
                text_animations.append(str(anim))

            img_path = child.get("image_path", "")
            if img_path:
                attached_images.append(img_path)

        box_img = box_node.get("image_path", "")
        if box_img:
            attached_images.insert(0, box_img)

        return {
            "dialog_id": dialog_box_id,
            "dialog_name": box_node.get("name", "Dialog"),
            "box_snapshot": copy.deepcopy(box_node),
            "children_snapshots": ordered_children,
            "speaker": speaker_name,
            "text_preview": dialog_text,
            "animations": text_animations,
            "images": attached_images,
        }

    def _ensure_scene_dialog_sequence(self, scene: dict) -> list[dict]:
        """Memastikan tiap scene memiliki `dialog_sequence` terbaru beserta semua child-nya."""
        if self.dialog_panel is not None and hasattr(self.dialog_panel, "_ensure_scene_sequence"):
            return self.dialog_panel._ensure_scene_sequence(scene)

        if "dialog_sequence" not in scene or not isinstance(scene["dialog_sequence"], list):
            scene["dialog_sequence"] = []

        nodes = scene.get("nodes", [])
        dialog_boxes_chronological = [
            n for n in reversed(nodes) if n.get("type") == "dialog_box"
        ]
        valid_box_ids = {n["id"] for n in dialog_boxes_chronological}

        existing_seq = [
            step for step in scene["dialog_sequence"]
            if step.get("dialog_id") in valid_box_ids
        ]
        tracked_ids = {step["dialog_id"] for step in existing_seq}

        for box in dialog_boxes_chronological:
            bid = box["id"]
            if bid not in tracked_ids:
                captured = self._collect_dialog_bundle_from_scene(scene, bid)
                if captured:
                    captured["step_id"] = f"seq_{uuid.uuid4().hex[:8]}"
                    existing_seq.append(captured)
                    tracked_ids.add(bid)

        for idx, step in enumerate(existing_seq):
            latest = self._collect_dialog_bundle_from_scene(scene, step["dialog_id"])
            if latest:
                step.update(latest)
            step["order"] = idx + 1

        scene["dialog_sequence"] = existing_seq
        return existing_seq

    def _get_scene_order_list(self) -> list[str]:
        """
        Mengembalikan daftar terurut `scene_id` yang disimpan pada `manager.scene_timeline`.
        Scene baru otomatis ditambahkan di akhir urutan.
        """
        valid_ids = list(self.manager.scenes.keys())
        valid_set = set(valid_ids)

        raw_order = getattr(self.manager, "scene_timeline", None)
        if not isinstance(raw_order, list):
            raw_order = []
            setattr(self.manager, "scene_timeline", raw_order)

        cleaned = [sid for sid in raw_order if sid in valid_set]
        seen = set(cleaned)
        for sid in valid_ids:
            if sid not in seen:
                cleaned.append(sid)
                seen.add(sid)

        raw_order[:] = cleaned
        return cleaned

    def _build_timeline_entries(self) -> list[dict]:
        """Menyusun paket lengkap urutan Scene beserta seluruh `dialog_sequence` di dalamnya."""
        ordered_ids = self._get_scene_order_list()
        entries = []
        for idx, sid in enumerate(ordered_ids):
            scene = self.manager.scenes.get(sid)
            if not scene:
                continue
            dialogs = self._ensure_scene_dialog_sequence(scene)
            entries.append({
                "order": idx + 1,
                "scene_id": sid,
                "scene_name": scene.get("name", f"Scene {idx + 1}"),
                "bg_color": scene.get("bg_color", "#181818"),
                "bg_image_path": scene.get("bg_image_path", ""),
                "dialog_count": len(dialogs),
                "dialogs": dialogs,
            })
        return entries

    def _on_node_updated_debounced(self, *args):
        if self._internal_sync:
            return
        self._node_updated_timer.start()

    def _flush_node_updated(self):
        if self._internal_sync:
            return
        self.refresh_timeline_view()

    def _on_hierarchy_changed(self, *args):
        if self._internal_sync:
            return
        self.refresh_timeline_view()

    def _on_manager_scene_selected(self, scene_id: str):
        if self._internal_sync:
            return
        ordered_ids = self._get_scene_order_list()
        if scene_id in ordered_ids:
            self._active_scene_index = ordered_ids.index(scene_id)
            self._active_dialog_index = 0
        self.refresh_timeline_view()

    def _get_scene_icon(self) -> QIcon:
        cached = getattr(self, "_scene_icon_cache", None)
        if cached is None:
            cached = self._build_scene_icon()
            self._scene_icon_cache = cached
        return cached

    def _build_scene_icon(self) -> QIcon:
        if callable(self.load_icon):
            for name in ("scene_item", "scene", "logo"):
                ic = self.load_icon(name)
                if not ic.isNull():
                    return ic
        if callable(self.load_pixmap):
            for name in ("scene_item", "scene", "logo"):
                pix = self.load_pixmap(name, 26, 26)
                if not pix.isNull():
                    return QIcon(pix)
        return self.style().standardIcon(QStyle.SP_FileDialogDetailedView)

    def refresh_timeline_view(self):
        entries = self._build_timeline_entries()
        total_dialogs = sum(e["dialog_count"] for e in entries)
        self.lbl_counter.setText(f"{len(entries)} Scene · {total_dialogs} Dialog")

        self._render_scene_list(entries)

        if entries:
            if self._active_scene_index < 0 or self._active_scene_index >= len(entries):
                active_sid = self.manager.active_scene_id
                ordered_ids = [e["scene_id"] for e in entries]
                self._active_scene_index = (
                    ordered_ids.index(active_sid) if active_sid in ordered_ids else 0
                )
            self.scene_list.setCurrentRow(self._active_scene_index)
            self._update_detail_bar(entries[self._active_scene_index])
        else:
            self._active_scene_index = -1
            self._active_dialog_index = -1
            self.detail_bar.setText("Belum ada Scene di project ini.")

        self._update_controls_state(entries)

    def _render_scene_list(self, entries: list[dict]):
        current_row = self.scene_list.currentRow()
        self.scene_list.blockSignals(True)
        self.scene_list.clear()

        icon = self._get_scene_icon()
        total_scenes = len(entries)

        for idx, entry in enumerate(entries):
            order_num = idx + 1
            s_name = entry["scene_name"]
            dialogs = entry["dialogs"]
            d_count = len(dialogs)

            if d_count > 0:
                flow_names = [d.get("dialog_name", f"Dialog {i + 1}") for i, d in enumerate(dialogs[:3])]
                flow_str = " → ".join(flow_names)
                if d_count > 3:
                    flow_str += f" → (+{d_count - 3})"
            else:
                flow_str = "(Belum ada dialog di scene ini)"

            bg_img = entry.get("bg_image_path", "")
            bg_label = f"BG: {os.path.basename(bg_img)}" if bg_img else f"BG: {entry.get('bg_color', '#181818')}"
            next_target = (
                f"Lanjut ke #{order_num + 1} {entries[idx + 1]['scene_name']}"
                if idx < total_scenes - 1
                else "Akhir Timeline"
            )

            header_line = f"#{order_num}  {s_name}   ({d_count} Dialog)"
            sub_line = f"Urutan Dialog: {flow_str}"
            meta_line = f"{bg_label}  |  {next_target}"

            item = QListWidgetItem(f"{header_line}\n{sub_line}\n{meta_line}")
            item.setIcon(icon)
            item.setData(Qt.UserRole, entry["scene_id"])
            item.setData(Qt.UserRole + 1, idx)
            item.setToolTip(
                f"Timeline Scene #{order_num}: {s_name}\n"
                f"Klik untuk membuka Scene.\n"
                f"Klik ganda untuk menjalankan dari Dialog #1 di Scene ini."
            )
            self.scene_list.addItem(item)

        if 0 <= current_row < self.scene_list.count():
            self.scene_list.setCurrentRow(current_row)
        self.scene_list.blockSignals(False)

    def _update_detail_bar(self, entry: dict):
        order_num = entry["order"]
        s_name = entry["scene_name"]
        d_count = entry["dialog_count"]
        cur_d = max(1, self._active_dialog_index + 1) if d_count > 0 else 0
        if d_count > 0:
            self.detail_bar.setText(
                f"Timeline Scene #{order_num} ({s_name}) — "
                f"Dialog aktif {cur_d}/{d_count}. Setelah dialog #{d_count} selesai, otomatis pindah ke Scene berikutnya."
            )
        else:
            self.detail_bar.setText(
                f"Timeline Scene #{order_num} ({s_name}) — Tidak ada dialog; otomatis lanjut ke Scene berikutnya."
            )

    def _update_controls_state(self, entries: list[dict]):
        has_scenes = len(entries) > 0
        row = self.scene_list.currentRow()
        self.btn_move_up.setEnabled(has_scenes and row > 0)
        self.btn_move_down.setEnabled(has_scenes and 0 <= row < len(entries) - 1)
        self.btn_sync_timeline.setEnabled(has_scenes)
        self.btn_prev_entry.setEnabled(has_scenes)
        self.btn_next_entry.setEnabled(has_scenes)
        self.btn_reset_timeline.setEnabled(has_scenes)

    def _on_scene_item_clicked(self, item: QListWidgetItem):
        row = self.scene_list.row(item)
        entries = self._build_timeline_entries()
        if not (0 <= row < len(entries)):
            return

        self._active_scene_index = row
        self._active_dialog_index = 0
        entry = entries[row]
        self._update_detail_bar(entry)
        self._update_controls_state(entries)

        self._internal_sync = True
        try:
            self.manager.select_item_by_id(entry["scene_id"])
        finally:
            self._internal_sync = False

    def _on_scene_item_double_clicked(self, item: QListWidgetItem):
        row = self.scene_list.row(item)
        self.activate_timeline_position(row, 0, use_transition=True)

    def _on_rows_reordered_by_drag(self, parent, start, end, destination, row):
        new_order = []
        for i in range(self.scene_list.count()):
            sid = self.scene_list.item(i).data(Qt.UserRole)
            if sid and sid in self.manager.scenes:
                new_order.append(sid)

        if hasattr(self.manager, "push_undo_state"):
            self.manager.push_undo_state()
        self.manager.scene_timeline = new_order

        entries = self._build_timeline_entries()
        self._render_scene_list(entries)
        new_row = self.scene_list.currentRow()
        self._active_scene_index = new_row
        self._update_controls_state(entries)
        self.timeline_updated.emit(entries)

    def move_selected_scene_up(self):
        row = self.scene_list.currentRow()
        if row <= 0:
            return
        self._swap_scenes(row, row - 1)

    def move_selected_scene_down(self):
        row = self.scene_list.currentRow()
        ordered_ids = self._get_scene_order_list()
        if row < 0 or row >= len(ordered_ids) - 1:
            return
        self._swap_scenes(row, row + 1)

    def _swap_scenes(self, idx_a: int, idx_b: int):
        ordered_ids = self._get_scene_order_list()
        if not (0 <= idx_a < len(ordered_ids) and 0 <= idx_b < len(ordered_ids)):
            return

        if hasattr(self.manager, "push_undo_state"):
            self.manager.push_undo_state()

        ordered_ids[idx_a], ordered_ids[idx_b] = ordered_ids[idx_b], ordered_ids[idx_a]
        self.manager.scene_timeline = ordered_ids

        entries = self._build_timeline_entries()
        self._active_scene_index = idx_b
        self._render_scene_list(entries)
        self.scene_list.setCurrentRow(idx_b)
        self._update_detail_bar(entries[idx_b])
        self._update_controls_state(entries)
        self.timeline_updated.emit(entries)

    def sync_all_scenes_timeline(self):
        """Memperbarui seluruh snapshot Scene dan Dialog di Timeline."""
        entries = self._build_timeline_entries()
        self.refresh_timeline_view()
        self.timeline_updated.emit(entries)

    def _apply_dialog_visibility_in_scene(self, scene: dict, active_dialog_id: str | None):
        """Menampilkan dialog aktif beserta child-nya dan menyembunyikan dialog lain di scene."""
        nodes = scene.get("nodes", [])
        node_map = {n["id"]: n for n in nodes}
        all_dialog_ids = [n["id"] for n in nodes if n.get("type") == "dialog_box"]

        for did in all_dialog_ids:
            if did == active_dialog_id:
                continue
            box = node_map.get(did)
            if box and box.get("visible", True):
                self.manager.update_item_properties(did, {"visible": False}, record_history=False)

        if active_dialog_id:
            for cid in self._get_descendant_ids(nodes, active_dialog_id):
                cnode = node_map.get(cid)
                if cnode and not cnode.get("visible", True):
                    self.manager.update_item_properties(cid, {"visible": True}, record_history=False)

            active_box = node_map.get(active_dialog_id)
            if active_box and not active_box.get("visible", True):
                self.manager.update_item_properties(active_dialog_id, {"visible": True}, record_history=False)

    def _commit_timeline_position(self, scene_index: int, dialog_index: int):
        """Eksekusi pergantian Scene & Dialog secara atomik (dipanggil langsung atau di balik tirai hitam)."""
        entries = self._build_timeline_entries()
        if not (0 <= scene_index < len(entries)):
            return

        entry = entries[scene_index]
        scene_id = entry["scene_id"]
        scene = self.manager.scenes.get(scene_id)
        if not scene:
            return

        dialogs = entry["dialogs"]
        clamped_dialog_idx = (
            max(0, min(dialog_index, len(dialogs) - 1)) if dialogs else -1
        )

        old_scene_id = self.manager.active_scene_id
        scene_changed = old_scene_id != scene_id

        self._active_scene_index = scene_index
        self._active_dialog_index = clamped_dialog_idx

        self._internal_sync = True
        try:
            # 1. Sembunyikan terlebih dahulu semua dialog di scene lama sebelum ganti scene
            if scene_changed and old_scene_id in self.manager.scenes:
                self._apply_dialog_visibility_in_scene(self.manager.scenes[old_scene_id], None)

            # 2. Siapkan visibilitas dialog di scene target SEBELUM scene diaktifkan di viewport
            if clamped_dialog_idx >= 0:
                target_did = dialogs[clamped_dialog_idx].get("dialog_id")
                self._apply_dialog_visibility_in_scene(scene, target_did)
            else:
                self._apply_dialog_visibility_in_scene(scene, None)

            # 3. Pindah ke scene baru (sehingga background + dialog #1 muncul bersamaan dalam 1 frame)
            if scene_changed:
                self.manager.select_item_by_id(scene_id)
                self.timeline_scene_activated.emit(scene)

            if clamped_dialog_idx >= 0:
                if self.dialog_panel is not None and hasattr(self.dialog_panel, "activate_sequence_step"):
                    self.dialog_panel.activate_sequence_step(clamped_dialog_idx)
                else:
                    did = dialogs[clamped_dialog_idx].get("dialog_id")
                    if did:
                        self.manager.select_item_by_id(did)

            if self.gameplay_viewport is not None:
                self.gameplay_viewport.repaint()
        finally:
            self._internal_sync = False

        self.scene_list.setCurrentRow(scene_index)
        self._update_detail_bar(entry)
        self._update_controls_state(entries)

        if clamped_dialog_idx >= 0:
            self.timeline_step_activated.emit(scene_id, dialogs[clamped_dialog_idx])

    def activate_timeline_position(
        self,
        scene_index: int,
        dialog_index: int = 0,
        use_transition: bool = False,
    ):
        """
        Mengaktifkan Scene ke-`scene_index` beserta Dialog ke-`dialog_index` di dalamnya.
        Jika `use_transition=True` dan berpindah ke Scene berbeda di mode Gameplay,
        layar melakukan dip-to-black crossfade sehingga Scene lama tidak tertinggal.
        """
        entries = self._build_timeline_entries()
        if not (0 <= scene_index < len(entries)):
            return

        target_scene_id = entries[scene_index]["scene_id"]
        is_cross_scene = self.manager.active_scene_id != target_scene_id

        if (
            use_transition
            and is_cross_scene
            and self._curtain is not None
            and self.gameplay_viewport is not None
            and self.gameplay_viewport.isVisible()
        ):
            self._is_transitioning = True

            def _on_black():
                try:
                    self._commit_timeline_position(scene_index, dialog_index)
                finally:
                    self._is_transitioning = False

            self._curtain.play_dip_transition(_on_black, fade_in_ms=115, fade_out_ms=190)
        else:
            self._commit_timeline_position(scene_index, dialog_index)

    def step_forward(self):
        """
        Maju ke dialog berikutnya di scene sekarang.
        Jika semua dialog di scene sekarang sudah selesai, otomatis pindah ke Scene berikutnya
        dengan transisi halus dan memulai dari Dialog #1 di Scene baru tersebut.
        """
        if self._is_transitioning:
            return

        entries = self._build_timeline_entries()
        if not entries:
            return

        if self._active_scene_index < 0 or self._active_scene_index >= len(entries):
            self.activate_timeline_position(0, 0, use_transition=False)
            return

        cur_entry = entries[self._active_scene_index]
        dialogs = cur_entry["dialogs"]
        next_dialog_idx = self._active_dialog_index + 1

        # Masih ada dialog berikutnya di Scene saat ini (transisi langsung antar-dialog)
        if 0 <= next_dialog_idx < len(dialogs):
            self.activate_timeline_position(
                self._active_scene_index, next_dialog_idx, use_transition=False
            )
            return

        # Dialog di Scene saat ini sudah habis -> pindah mulus ke Scene berikutnya
        next_scene_idx = self._active_scene_index + 1
        if next_scene_idx < len(entries):
            self.activate_timeline_position(next_scene_idx, 0, use_transition=True)
        else:
            self.timeline_finished.emit()

    def step_backward(self):
        """Mundur ke dialog sebelumnya, atau kembali ke dialog terakhir di Scene sebelumnya."""
        if self._is_transitioning:
            return

        entries = self._build_timeline_entries()
        if not entries:
            return

        if self._active_scene_index < 0 or self._active_scene_index >= len(entries):
            self.activate_timeline_position(0, 0, use_transition=False)
            return

        prev_dialog_idx = self._active_dialog_index - 1
        if prev_dialog_idx >= 0:
            self.activate_timeline_position(
                self._active_scene_index, prev_dialog_idx, use_transition=False
            )
            return

        prev_scene_idx = self._active_scene_index - 1
        if prev_scene_idx >= 0:
            prev_dialogs = entries[prev_scene_idx]["dialogs"]
            last_dialog_idx = max(0, len(prev_dialogs) - 1)
            self.activate_timeline_position(prev_scene_idx, last_dialog_idx, use_transition=True)

    def reset_timeline(self):
        """Kembali ke Scene #1 dan Dialog #1 paling awal."""
        if self._curtain is not None:
            self._curtain.cancel()
        self._is_transitioning = False
        entries = self._build_timeline_entries()
        if entries:
            self.activate_timeline_position(0, 0, use_transition=False)

    def handle_gameplay_click(self, gameplay_viewport=None):
        """
        Logika klik layar Gameplay lintas-Scene:
        - Abaikan klik saat transisi antar-scene sedang berlangsung.
        - Delegasikan deteksi & penyelesaian animasi langsung ke DialogPanel agar Dialog #1
          di setiap Scene juga bisa di-skip animasinya pada klik pertama.
        - Jika animasi sudah selesai, lanjut ke dialog berikutnya atau transisi ke Scene berikutnya.
        """
        if self._is_transitioning:
            return

        if self.dialog_panel is not None and hasattr(self.dialog_panel, "_detect_and_finish_viewport_animation"):
            if self.dialog_panel._detect_and_finish_viewport_animation(gameplay_viewport):
                return

        self.step_forward()

    def get_runtime_timeline(self) -> list[dict]:
        """
        Helper untuk Runtime / Play Mode:
        Mengembalikan seluruh urutan Scene lengkap beserta `dialogs` (berisi `box_snapshot`,
        `children_snapshots`, teks, gambar, animasi, dan `visible=True`) untuk dijalankan
        berurutan dari Scene pertama hingga Scene terakhir.
        """
        entries = copy.deepcopy(self._build_timeline_entries())
        for entry in entries:
            for step in entry.get("dialogs", []):
                if isinstance(step.get("box_snapshot"), dict):
                    step["box_snapshot"]["visible"] = True
                for child in step.get("children_snapshots", []):
                    if isinstance(child, dict):
                        child["visible"] = True
        return entries