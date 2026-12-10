# /components/panels/dialog_panel.py
import copy
import uuid
from PySide6.QtCore import Qt, QTimer, Signal, QAbstractAnimation
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QWidget, QListWidgetItem, QSizePolicy, QStyle

from components.panels.ui.dialog_panel_ui import setup_dialog_panel_ui


class DialogPanel(QWidget):
    """
    Dialog Sequence Panel untuk NOV Engine:
    - Mengatur urutan (sequence) kemunculan dialog di gameplay (Dialog 1 -> Dialog 2 -> dst.).
    - Menyimpan seluruh state & isi di dalam setiap dialog (animasi teks, isi teks, nama karakter,
      gambar/portrait, warna, ukuran, dan seluruh child node di Hierarchy).
    - Mendukung reordering urutan, sinkronisasi otomatis dengan Hierarchy, serta Preview Sequence.
    """

    sequence_step_activated = Signal(dict)
    sequence_updated = Signal(str, list)

    def __init__(self, item_manager, load_pixmap_fn=None, load_icon_fn=None, parent=None):
        super().__init__(parent)
        self.manager = item_manager
        self.load_pixmap = load_pixmap_fn
        self.load_icon = load_icon_fn

        self._active_step_index: int = -1
        self._is_playing_preview: bool = False
        self._internal_sync: bool = False
        self._step_animation_completed: bool = False

        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        setup_dialog_panel_ui(self)
        self._bind_ui_events()
        self._connect_signals()
        self.refresh_sequence_view()

    def _bind_ui_events(self):
        self.btn_move_up.clicked.connect(self.move_selected_step_up)
        self.btn_move_down.clicked.connect(self.move_selected_step_down)
        self.btn_sync_snapshot.clicked.connect(self.capture_all_steps_from_scene)
        self.btn_prev_step.clicked.connect(self.step_backward)
        self.btn_next_step.clicked.connect(self.step_forward)
        self.btn_reset_seq.clicked.connect(self.reset_sequence)

        self.seq_list.itemClicked.connect(self._on_step_item_clicked)
        self.seq_list.itemDoubleClicked.connect(self._on_step_item_double_clicked)
        self.seq_list.model().rowsMoved.connect(self._on_rows_reordered_by_drag)

    def _connect_signals(self):
        # Debounce: node_updated dikirim pada SETIAP mouse-move saat drag; rebuild list cukup sekali setelah berhenti.
        self._node_updated_timer = QTimer(self)
        self._node_updated_timer.setSingleShot(True)
        self._node_updated_timer.setInterval(200)
        self._node_updated_timer.timeout.connect(self._flush_node_updated)

        self.manager.scene_created.connect(lambda _: self.refresh_sequence_view())
        self.manager.scene_selected.connect(lambda _: self.refresh_sequence_view())
        self.manager.node_added.connect(self._on_node_added)
        self.manager.node_updated.connect(self._on_node_updated)
        self.manager.item_deleted.connect(self._on_item_deleted)
        self.manager.nodes_reordered.connect(lambda _: self.refresh_sequence_view())
        if hasattr(self.manager, "project_reloaded"):
            self.manager.project_reloaded.connect(self.refresh_sequence_view)

    def _get_active_scene(self) -> dict | None:
        sid = self.manager.active_scene_id
        if not sid or sid not in self.manager.scenes:
            return None
        return self.manager.scenes[sid]

    def _get_descendant_ids(self, nodes: list[dict], root_id: str) -> list[str]:
        """Mengembalikan daftar seluruh ID child & grandchild di bawah root_id."""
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
        """
        Mengambil seluruh state dialog_box beserta semua child & sub-child di dalamnya
        (teks dialog, nama karakter, animasi teks, gambar portrait, panel, dll.).
        """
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

    def _ensure_scene_sequence(self, scene: dict) -> list:
        """
        Menyinkronkan daftar sequence milik scene dengan node dialog_box yang ada di Hierarchy.
        Dialog yang ditambahkan lebih dulu tetap berada di urutan depan (FIFO).
        """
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
                # Pertahankan full_text asli jika saat ini node sedang dalam animasi typewriter
                old_full = step.get("full_text_map", {})
                new_full = {}
                for c in latest.get("children_snapshots", []):
                    cid = c.get("id")
                    txt = c.get("text", "")
                    if cid:
                        prev_txt = old_full.get(cid, "")
                        new_full[cid] = prev_txt if (prev_txt and len(prev_txt) > len(txt)) else txt
                latest["full_text_map"] = new_full
                step.update(latest)
            step["order"] = idx + 1

        scene["dialog_sequence"] = existing_seq
        return existing_seq

    def _on_node_added(self, scene_id: str, node_data: dict):
        if self._internal_sync:
            return
        self.refresh_sequence_view()

    def _on_node_updated(self, node_data: dict):
        if self._internal_sync:
            return
        self._node_updated_timer.start()

    def _flush_node_updated(self):
        if self._internal_sync:
            return
        scene = self._get_active_scene()
        if not scene:
            return
        self._ensure_scene_sequence(scene)
        self._render_sequence_list(scene)

    def _on_item_deleted(self, item_id: str, item_type: str):
        if self._internal_sync:
            return
        self.refresh_sequence_view()

    def _get_step_icon(self) -> QIcon:
        cached = getattr(self, "_step_icon_cache", None)
        if cached is None:
            cached = self._build_step_icon()
            self._step_icon_cache = cached
        return cached

    def _build_step_icon(self) -> QIcon:
        if callable(self.load_icon):
            ic = self.load_icon("dialog_box")
            if not ic.isNull():
                return ic
        if callable(self.load_pixmap):
            pix = self.load_pixmap("dialog_box", 28, 28)
            if pix.isNull():
                pix = self.load_pixmap("chat", 28, 28)
            if not pix.isNull():
                return QIcon(pix)
        return self.style().standardIcon(QStyle.SP_FileDialogContentsView)

    def refresh_sequence_view(self):
        scene = self._get_active_scene()
        self.seq_list.clear()

        if not scene:
            self.lbl_counter.setText("0 Step")
            self.detail_bar.setText("Tidak ada Scene aktif.")
            self._update_controls_state(0)
            return

        seq = self._ensure_scene_sequence(scene)
        self._render_sequence_list(scene)

        if seq:
            if self._active_step_index < 0 or self._active_step_index >= len(seq):
                self._active_step_index = 0
            self.seq_list.setCurrentRow(self._active_step_index)
            self._update_detail_bar(seq[self._active_step_index])
        else:
            self._active_step_index = -1
            self.detail_bar.setText(
                "Belum ada Dialog di scene ini. Tambahkan 'Single Dialog' atau 'Dialog Template' dari Hierarchy."
            )

        self._update_controls_state(len(seq))

    def _render_sequence_list(self, scene: dict):
        current_row = self.seq_list.currentRow()
        self.seq_list.blockSignals(True)
        self.seq_list.clear()

        seq = scene.get("dialog_sequence", [])
        icon = self._get_step_icon()

        for idx, step in enumerate(seq):
            order_num = idx + 1
            d_name = step.get("dialog_name", f"Dialog {order_num}")
            speaker = step.get("speaker", "").strip()
            text_raw = step.get("text_preview", "").strip().replace("\n", " ")
            if len(text_raw) > 46:
                text_raw = text_raw[:43] + "..."

            child_count = len(step.get("children_snapshots", []))
            img_count = len(step.get("images", []))
            anims = step.get("animations", [])
            anim_label = f" | Anim: {', '.join(anims)}" if anims else ""
            img_label = f" | Img: {img_count}" if img_count else ""

            header_line = f"#{order_num}  {d_name}"
            if speaker:
                header_line += f"  [{speaker}]"

            sub_line = f"\"{text_raw}\"" if text_raw else "(Kosong - klik Sync Isi setelah mengedit teks)"
            meta_line = f"Child: {child_count}{img_label}{anim_label}"

            item = QListWidgetItem(f"{header_line}\n{sub_line}\n{meta_line}")
            item.setIcon(icon)
            item.setData(Qt.UserRole, step.get("dialog_id"))
            item.setData(Qt.UserRole + 1, idx)
            item.setToolTip(
                f"Urutan Gameplay #{order_num}: {d_name}\n"
                f"Klik untuk memilih dialog di Hierarchy.\n"
                f"Klik ganda atau tekan Next/Prev untuk menguji tampilan gameplay."
            )
            self.seq_list.addItem(item)

        self.lbl_counter.setText(f"{len(seq)} Step")
        if 0 <= current_row < self.seq_list.count():
            self.seq_list.setCurrentRow(current_row)
        self.seq_list.blockSignals(False)

    def _update_controls_state(self, total_steps: int):
        has_steps = total_steps > 0
        row = self.seq_list.currentRow()
        self.btn_move_up.setEnabled(has_steps and row > 0)
        self.btn_move_down.setEnabled(has_steps and 0 <= row < total_steps - 1)
        self.btn_sync_snapshot.setEnabled(has_steps)
        self.btn_prev_step.setEnabled(has_steps and row > 0)
        self.btn_next_step.setEnabled(has_steps and 0 <= row < total_steps - 1)
        self.btn_reset_seq.setEnabled(has_steps)

    def _update_detail_bar(self, step: dict):
        order_num = step.get("order", 1)
        d_name = step.get("dialog_name", "Dialog")
        children = step.get("children_snapshots", [])
        imgs = step.get("images", [])
        anims = step.get("animations", [])
        self.detail_bar.setText(
            f"Gameplay Step #{order_num} ({d_name}) — "
            f"Menyimpan {len(children)} elemen child, {len(imgs)} gambar, "
            f"animasi: {', '.join(anims) if anims else 'default'}."
        )

    def _on_step_item_clicked(self, item: QListWidgetItem):
        row = self.seq_list.row(item)
        self._active_step_index = row
        scene = self._get_active_scene()
        if not scene:
            return
        seq = scene.get("dialog_sequence", [])
        if 0 <= row < len(seq):
            step = seq[row]
            self._update_detail_bar(step)
            self._update_controls_state(len(seq))
            dialog_id = step.get("dialog_id")
            if dialog_id:
                self.manager.select_item_by_id(dialog_id)

    def _on_step_item_double_clicked(self, item: QListWidgetItem):
        row = self.seq_list.row(item)
        self.activate_sequence_step(row)

    def _on_rows_reordered_by_drag(self, parent, start, end, destination, row):
        scene = self._get_active_scene()
        if not scene:
            return
        seq = scene.get("dialog_sequence", [])
        lookup = {s["dialog_id"]: s for s in seq}

        new_seq = []
        for i in range(self.seq_list.count()):
            did = self.seq_list.item(i).data(Qt.UserRole)
            if did in lookup:
                new_seq.append(lookup[did])

        for idx, s in enumerate(new_seq):
            s["order"] = idx + 1

        scene["dialog_sequence"] = new_seq
        self._render_sequence_list(scene)
        new_row = self.seq_list.currentRow()
        self._active_step_index = new_row
        self._update_controls_state(len(new_seq))
        self.sequence_updated.emit(self.manager.active_scene_id, new_seq)

    def move_selected_step_up(self):
        row = self.seq_list.currentRow()
        if row <= 0:
            return
        self._swap_steps(row, row - 1)

    def move_selected_step_down(self):
        row = self.seq_list.currentRow()
        scene = self._get_active_scene()
        if not scene:
            return
        seq = scene.get("dialog_sequence", [])
        if row < 0 or row >= len(seq) - 1:
            return
        self._swap_steps(row, row + 1)

    def _swap_steps(self, idx_a: int, idx_b: int):
        scene = self._get_active_scene()
        if not scene:
            return
        seq = scene.get("dialog_sequence", [])
        if not (0 <= idx_a < len(seq) and 0 <= idx_b < len(seq)):
            return

        self.manager.push_undo_state()
        seq[idx_a], seq[idx_b] = seq[idx_b], seq[idx_a]
        for idx, s in enumerate(seq):
            s["order"] = idx + 1

        self._active_step_index = idx_b
        self._render_sequence_list(scene)
        self.seq_list.setCurrentRow(idx_b)
        self._update_detail_bar(seq[idx_b])
        self._update_controls_state(len(seq))
        self.sequence_updated.emit(self.manager.active_scene_id, seq)

    def capture_all_steps_from_scene(self):
        """Memperbarui snapshot seluruh step dari kondisi node terkini di Hierarchy."""
        scene = self._get_active_scene()
        if not scene:
            return
        self.manager.push_undo_state()
        seq = self._ensure_scene_sequence(scene)
        self._render_sequence_list(scene)
        row = self.seq_list.currentRow()
        if 0 <= row < len(seq):
            self._update_detail_bar(seq[row])
        self.sequence_updated.emit(self.manager.active_scene_id, seq)

    def activate_sequence_step(self, step_index: int):
        """
        Menjalankan langkah sequence ke-`step_index`:
        - Menyembunyikan parent `dialog_box` non-aktif terlebih dahulu.
        - Otomatis meng-unhide child/grandchild di dalam dialog aktif jika sebelumnya ter-hide,
          lalu menampilkan parent `dialog_box` aktif secara serentak.
        """
        scene = self._get_active_scene()
        if not scene:
            return
        seq = self._ensure_scene_sequence(scene)
        if not (0 <= step_index < len(seq)):
            return

        self._active_step_index = step_index
        self._step_animation_completed = False
        active_step = seq[step_index]
        active_dialog_id = active_step.get("dialog_id")

        all_seq_dialog_ids = [s.get("dialog_id") for s in seq if s.get("dialog_id")]
        nodes = scene.get("nodes", [])
        node_map = {n["id"]: n for n in nodes}

        self._internal_sync = True
        try:
            # 1. Sembunyikan terlebih dahulu semua parent dialog_box lain
            for did in all_seq_dialog_ids:
                if did == active_dialog_id:
                    continue
                parent_box = node_map.get(did)
                if parent_box and parent_box.get("visible", True):
                    self.manager.update_item_properties(
                        did, {"visible": False}, record_history=False
                    )

            # 2. Pastikan seluruh child di dalam dialog aktif otomatis ter-unhide sebelum parent ditampilkan
            if active_dialog_id:
                for child_id in self._get_descendant_ids(nodes, active_dialog_id):
                    child_node = node_map.get(child_id)
                    if child_node and not child_node.get("visible", True):
                        self.manager.update_item_properties(
                            child_id, {"visible": True}, record_history=False
                        )

                # 3. Tampilkan parent dialog_box yang aktif secara serentak
                active_box = node_map.get(active_dialog_id)
                if active_box and not active_box.get("visible", True):
                    self.manager.update_item_properties(
                        active_dialog_id, {"visible": True}, record_history=False
                    )
        finally:
            self._internal_sync = False

        # Perbarui snapshot step aktif agar status visible=True ikut tersimpan
        refreshed = self._collect_dialog_bundle_from_scene(scene, active_dialog_id)
        if refreshed:
            active_step.update(refreshed)

        self.seq_list.setCurrentRow(step_index)
        self._update_detail_bar(active_step)
        self._update_controls_state(len(seq))
        if active_dialog_id:
            self.manager.select_item_by_id(active_dialog_id)
        self.sequence_step_activated.emit(active_step)

    def step_forward(self):
        scene = self._get_active_scene()
        if not scene:
            return
        seq = scene.get("dialog_sequence", [])
        next_idx = self._active_step_index + 1
        if 0 <= next_idx < len(seq):
            self.activate_sequence_step(next_idx)

    def step_backward(self):
        scene = self._get_active_scene()
        if not scene:
            return
        seq = scene.get("dialog_sequence", [])
        prev_idx = self._active_step_index - 1
        if 0 <= prev_idx < len(seq):
            self.activate_sequence_step(prev_idx)

    def reset_sequence(self):
        """Selalu kembali dan jalankan sequence dari urutan paling awal (Step #1)."""
        scene = self._get_active_scene()
        if not scene:
            return
        seq = self._ensure_scene_sequence(scene)
        if seq:
            self._active_step_index = 0
            self._step_animation_completed = False
            self.activate_sequence_step(0)

    def current_step_has_animation(self) -> bool:
        """Memeriksa apakah dialog aktif pada step sekarang memiliki animasi teks/node."""
        scene = self._get_active_scene()
        if not scene:
            return False
        seq = scene.get("dialog_sequence", [])
        if 0 <= self._active_step_index < len(seq):
            step = seq[self._active_step_index]
            if step.get("animations"):
                return True
            box = step.get("box_snapshot", {})
            box_anim = box.get("animation") or box.get("text_animation") or box.get("anim_type")
            if box_anim and str(box_anim).lower() != "none":
                return True
        return False

    def _detect_and_finish_viewport_animation(self, gameplay_viewport) -> bool:
        """
        Mendeteksi semua bentuk animasi aktif di GameplayViewport (QTimer, QAbstractAnimation,
        flag boolean, maupun typewriter child item) dan menyelesaikannya secara instan.
        Mengembalikan True jika ada animasi yang baru saja di-skip/diselesaikan.
        """
        if gameplay_viewport is None:
            return False

        # 1. Cek method khusus finish/skip animasi di GameplayViewport terlebih dahulu
        for check_fn_name, finish_fn_name in (
            ("is_animating", "finish_animation"),
            ("is_typing", "finish_typewriter"),
            ("has_active_animation", "complete_animation"),
            ("is_playing_animation", "skip_text_animation"),
        ):
            check_fn = getattr(gameplay_viewport, check_fn_name, None)
            finish_fn = getattr(gameplay_viewport, finish_fn_name, None)
            if callable(check_fn) and callable(finish_fn):
                try:
                    if check_fn() is True:
                        finish_fn()
                        return True
                except TypeError:
                    pass

        # 2. Kumpulkan seluruh QTimer aktif (baik QObject child maupun atribut langsung)
        active_timers: list[QTimer] = [
            t for t in gameplay_viewport.findChildren(QTimer)
            if t.isActive() and t.interval() > 0
        ]
        for attr_name in dir(gameplay_viewport):
            if attr_name.startswith("__"):
                continue
            val = getattr(gameplay_viewport, attr_name, None)
            if isinstance(val, QTimer) and val.isActive() and val.interval() > 0:
                if val not in active_timers:
                    active_timers.append(val)

        # 3. Kumpulkan seluruh QAbstractAnimation (QPropertyAnimation / QVariantAnimation) yang berjalan
        active_qanims: list[QAbstractAnimation] = [
            a for a in gameplay_viewport.findChildren(QAbstractAnimation)
            if a.state() == QAbstractAnimation.Running
        ]
        for attr_name in dir(gameplay_viewport):
            if attr_name.startswith("__"):
                continue
            val = getattr(gameplay_viewport, attr_name, None)
            if isinstance(val, QAbstractAnimation) and val.state() == QAbstractAnimation.Running:
                if val not in active_qanims:
                    active_qanims.append(val)

        # 4. Cek flag boolean animasi di viewport maupun scene/item di dalamnya
        flag_active = False
        for attr_name in dir(gameplay_viewport):
            if attr_name.startswith("__"):
                continue
            if any(k in attr_name.lower() for k in ("animat", "typing", "typewriter", "playing_text")):
                val = getattr(gameplay_viewport, attr_name, None)
                if isinstance(val, bool) and val:
                    flag_active = True
                    break

        # 5. Cek apakah ada teks dialog yang sedang terpotong oleh efek typewriter
        scene = self._get_active_scene()
        truncated_targets: list[tuple[str, str]] = []
        if scene:
            seq = scene.get("dialog_sequence", [])
            if 0 <= self._active_step_index < len(seq):
                step = seq[self._active_step_index]
                full_map = step.get("full_text_map", {})
                nodes = scene.get("nodes", [])
                node_map = {n["id"]: n for n in nodes}
                for child in step.get("children_snapshots", []):
                    cid = child.get("id")
                    full_txt = full_map.get(cid) or child.get("text", "")
                    cur_node = node_map.get(cid)
                    cur_txt = cur_node.get("text", "") if cur_node else ""
                    if cid and full_txt and len(cur_txt) < len(full_txt):
                        truncated_targets.append((cid, full_txt))

        is_animating = bool(active_timers or active_qanims or flag_active or truncated_targets)

        # Fallback untuk Dialog #1 saat baru tampil jika memiliki animasi terdaftar dan belum di-skip
        if not is_animating and not self._step_animation_completed and self.current_step_has_animation():
            # Periksa apakah viewport punya method finish_animation yang bisa langsung dipanggil
            for finish_method in (
                "finish_animation",
                "complete_animation",
                "skip_text_animation",
                "finish_typewriter",
                "complete_current_animation",
                "reveal_all_text",
            ):
                fn = getattr(gameplay_viewport, finish_method, None)
                if callable(fn):
                    fn()
                    self._step_animation_completed = True
                    return True

        if not is_animating:
            return False

        # Hentikan timer & langsung lompatkan QAbstractAnimation ke akhir (setCurrentTime(totalDuration))
        for t in active_timers:
            t.stop()

        for anim in active_qanims:
            total_dur = anim.totalDuration()
            if total_dur > 0:
                anim.setCurrentTime(total_dur)
            anim.stop()

        for finish_method in (
            "finish_animation",
            "complete_animation",
            "skip_text_animation",
            "finish_typewriter",
            "complete_current_animation",
            "stop_animation",
            "reveal_all_text",
        ):
            fn = getattr(gameplay_viewport, finish_method, None)
            if callable(fn):
                fn()
                break

        for flag_name in ("is_animating", "_is_animating", "is_text_animating", "typing_active"):
            if hasattr(gameplay_viewport, flag_name):
                setattr(gameplay_viewport, flag_name, False)

        # Pulihkan teks penuh jika sempat terpotong typewriter
        for cid, full_txt in truncated_targets:
            self.manager.update_item_properties(cid, {"text": full_txt}, record_history=False)

        if hasattr(gameplay_viewport, "update"):
            gameplay_viewport.update()

        self._step_animation_completed = True
        return True

    def handle_gameplay_click(self, gameplay_viewport=None) -> bool:
        """
        Logika klik layar Gameplay standar Visual Novel:
        - Klik 1 (saat animasi masih berjalan): selesaikan animasi secara instan & tahan di step ini (return True).
        - Klik 2 (setelah animasi selesai, atau jika dialog tidak punya animasi): lanjut ke step berikutnya (return False).
        """
        if self._detect_and_finish_viewport_animation(gameplay_viewport):
            return True

        self.step_forward()
        return False

    def get_runtime_sequence(self, scene_id: str = None) -> list:
        """
        Helper untuk Runtime / Play Mode:
        Mengembalikan daftar terurut langkah dialog lengkap beserta snapshot isi,
        animasi teks, dan gambar untuk dieksekusi berurutan di gameplay.
        Otomatis memastikan parent maupun child pada setiap langkah berstatus visible=True.
        """
        sid = scene_id or self.manager.active_scene_id
        scene = self.manager.scenes.get(sid)
        if not scene:
            return []
        seq = copy.deepcopy(self._ensure_scene_sequence(scene))
        for step in seq:
            if isinstance(step.get("box_snapshot"), dict):
                step["box_snapshot"]["visible"] = True
            for child in step.get("children_snapshots", []):
                if isinstance(child, dict):
                    child["visible"] = True
        return seq