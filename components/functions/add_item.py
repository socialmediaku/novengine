# /components/functions/add_item.py
import os
import json
import copy
import uuid
import shutil
from PySide6.QtCore import QObject, Signal, QTimer

from components.items.scene_item import create_scene_data
from components.items.panel_item import create_panel_data
from components.items.text_item import create_text_data, create_dialogue_bundle, clamp_child_inside_box
from components.items.single_text_item import create_single_text_data
from components.items.text_pro_item import (
    create_single_text_pro_data,
    create_single_dialog_data,
    create_dialog_template_bundle,
    ensure_dialog_folder_and_file,
)


RESOLUTION_PRESETS = [
    ("1920 × 1080 (Full HD 16:9)", 1920, 1080),
    ("1280 × 720 (HD 16:9)", 1280, 720),
    ("1080 × 720 (3:2)", 1080, 720),
    ("1600 × 900 (HD+ 16:9)", 1600, 900),
    ("1080 × 1920 (Mobile Portrait 9:16)", 1080, 1920),
]


class ItemManager(QObject):
    """Single Source of Truth + History Stack (Undo/Redo penuh) + Per-Project Assets Folder."""

    scene_created = Signal(dict)
    scene_renamed = Signal(str, str)
    scene_selected = Signal(str)
    node_added = Signal(str, dict)
    item_selected = Signal(dict)
    node_updated = Signal(dict)
    item_deleted = Signal(str, str)
    selection_cleared = Signal()
    resolution_changed = Signal(int, int)
    nodes_reordered = Signal(str)
    project_reloaded = Signal()
    project_assets_dir_changed = Signal(str)
    history_changed = Signal(bool, bool)

    def __init__(self, base_dir: str = None):
        super().__init__()
        self.base_dir = base_dir or os.getcwd()
        self.scenes = {}
        self.active_scene_id = None
        self.selected_item_id = None
        self.canvas_width = 1920
        self.canvas_height = 1080
        self._scene_counter = 0
        self._panel_counter = 0
        self._text_counter = 0
        self._single_text_counter = 0
        self._single_text_pro_counter = 0
        self._single_dialog_counter = 0
        self._dialog_template_counter = 0

        self.current_project_path = None
        self.temp_workspace_dir = os.path.join(self.base_dir, "_unsaved_project_assets")
        if os.path.exists(self.temp_workspace_dir):
            shutil.rmtree(self.temp_workspace_dir, ignore_errors=True)
        os.makedirs(self.temp_workspace_dir, exist_ok=True)
        self.current_assets_dir = self.temp_workspace_dir

        self._undo_stack = []
        self._redo_stack = []
        self._is_restoring_history = False

        # Index id -> (scene_id, posisi) untuk get_item_by_id (selalu diverifikasi sebelum dipakai).
        self._node_lookup: dict[str, tuple[str, int]] = {}

        # Penulisan file .dialog.json ditunda (debounce) agar tidak menulis disk di setiap mouse-move saat drag.
        self._dialog_sync_pending: set[str] = set()
        self._dialog_sync_timer = QTimer(self)
        self._dialog_sync_timer.setSingleShot(True)
        self._dialog_sync_timer.setInterval(350)
        self._dialog_sync_timer.timeout.connect(self.flush_pending_dialog_files)

    def _derive_assets_dir_for_project(self, project_file_path: str) -> str:
        folder = os.path.dirname(os.path.abspath(project_file_path))
        stem = os.path.splitext(os.path.basename(project_file_path))[0]
        return os.path.join(folder, f"{stem}_assets")

    def _emit_history_state(self):
        self.history_changed.emit(len(self._undo_stack) > 0, len(self._redo_stack) > 0)

    def can_undo(self) -> bool:
        return len(self._undo_stack) > 0

    def can_redo(self) -> bool:
        return len(self._redo_stack) > 0

    def capture_snapshot(self) -> dict:
        return {
            "scenes": copy.deepcopy(self.scenes),
            "active_scene_id": self.active_scene_id,
            "selected_item_id": self.selected_item_id,
            "canvas_width": int(self.canvas_width),
            "canvas_height": int(self.canvas_height),
        }

    def purge_deleted_file_from_history(self, deleted_paths: list[str] = None, deleted_ids: list[str] = None):
        """
        Menghapus permanen node (termasuk seluruh child-nya) dan membersihkan referensi gambar
        yang file fisiknya sudah dihapus dari seluruh riwayat Undo/Redo agar tidak kembali saat Ctrl+Z.
        """
        abs_deleted = {os.path.abspath(p) for p in (deleted_paths or []) if p}
        id_set = set(deleted_ids or [])

        def _sanitize_snapshot(snapshot):
            scenes_dict = snapshot.get("scenes") if isinstance(snapshot, dict) else None
            if not isinstance(scenes_dict, dict):
                return

            for sid in list(scenes_dict.keys()):
                if sid in id_set:
                    del scenes_dict[sid]

            for scene in scenes_dict.values():
                bg_path = scene.get("bg_image_path", "")
                if bg_path and (os.path.abspath(bg_path) in abs_deleted or not os.path.exists(bg_path)):
                    scene["bg_image_path"] = ""

                nodes = scene.get("nodes", [])
                ids_to_purge = set(id_set)
                for node in nodes:
                    nid = node.get("id")
                    dfp = node.get("dialog_file_path", "")
                    if dfp and (os.path.abspath(dfp) in abs_deleted or not os.path.exists(dfp)):
                        ids_to_purge.add(nid)

                added = True
                while added:
                    added = False
                    for node in nodes:
                        if node.get("parent_id") in ids_to_purge and node.get("id") not in ids_to_purge:
                            ids_to_purge.add(node.get("id"))
                            added = True

                cleaned_nodes = []
                for node in nodes:
                    if node.get("id") in ids_to_purge:
                        continue

                    img_path = node.get("image_path", "")
                    if img_path and (os.path.abspath(img_path) in abs_deleted or not os.path.exists(img_path)):
                        node["image_path"] = ""

                    cleaned_nodes.append(node)
                scene["nodes"] = cleaned_nodes

        for stack_name in ("_undo_stack", "undo_stack", "_redo_stack", "redo_stack", "history"):
            stack = getattr(self, stack_name, None)
            if isinstance(stack, list):
                for entry in stack:
                    if isinstance(entry, dict):
                        _sanitize_snapshot(entry)

    def push_custom_snapshot(self, snapshot: dict):
        if self._is_restoring_history or not snapshot:
            return
        # Bandingkan langsung dengan state hidup (tanpa membuat deepcopy hanya untuk dibandingkan).
        if snapshot["scenes"] == self.scenes and (
            snapshot["canvas_width"] == int(self.canvas_width)
            and snapshot["canvas_height"] == int(self.canvas_height)
            and snapshot["active_scene_id"] == self.active_scene_id
        ):
            return
        if self._undo_stack and self._undo_stack[-1]["scenes"] == snapshot["scenes"] and (
            self._undo_stack[-1]["canvas_width"] == snapshot["canvas_width"]
            and self._undo_stack[-1]["canvas_height"] == snapshot["canvas_height"]
        ):
            return
        # `snapshot` selalu hasil capture_snapshot() (sudah deepcopy independen) dan hanya di-push sekali.
        self._undo_stack.append(snapshot)
        if len(self._undo_stack) > 60:
            self._undo_stack.pop(0)
        self._redo_stack.clear()
        self._emit_history_state()

    def push_undo_state(self):
        self.push_custom_snapshot(self.capture_snapshot())

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        self._redo_stack.append(self.capture_snapshot())
        prev_state = self._undo_stack.pop()
        self._apply_snapshot(prev_state)
        self._emit_history_state()
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            return False
        self._undo_stack.append(self.capture_snapshot())
        next_state = self._redo_stack.pop()
        self._apply_snapshot(next_state)
        self._emit_history_state()
        return True

    def _apply_snapshot(self, state: dict):
        self._is_restoring_history = True
        try:
            self.scenes = copy.deepcopy(state["scenes"])
            self._node_lookup.clear()
            self.active_scene_id = state.get("active_scene_id")
            self.selected_item_id = state.get("selected_item_id")
            self.canvas_width = int(state.get("canvas_width", 1920))
            self.canvas_height = int(state.get("canvas_height", 1080))

            self.resolution_changed.emit(self.canvas_width, self.canvas_height)

            if self.active_scene_id and self.active_scene_id in self.scenes:
                active_scene = self.scenes[self.active_scene_id]
                self.scene_selected.emit(self.active_scene_id)
                self.node_updated.emit(active_scene)
                for node in active_scene.get("nodes", []):
                    self.node_updated.emit(node)
            else:
                self.scene_selected.emit("")

            self.project_reloaded.emit()

            if self.selected_item_id:
                target = self.get_item_by_id(self.selected_item_id)
                if target:
                    self.item_selected.emit(target)
                    self.node_updated.emit(target)
                else:
                    self.selected_item_id = None
                    self.selection_cleared.emit()
            else:
                self.selection_cleared.emit()
        finally:
            self._is_restoring_history = False

    def _migrate_asset_paths(self, old_dir: str, new_dir: str):
        old_abs = os.path.abspath(old_dir)
        new_abs = os.path.abspath(new_dir)
        if old_abs == new_abs:
            os.makedirs(new_abs, exist_ok=True)
            return

        os.makedirs(new_abs, exist_ok=True)
        if os.path.isdir(old_abs):
            for entry in os.listdir(old_abs):
                src = os.path.join(old_abs, entry)
                dst = os.path.join(new_abs, entry)
                if not os.path.exists(dst):
                    if os.path.isdir(src):
                        shutil.copytree(src, dst)
                    else:
                        shutil.copy2(src, dst)

        for scene in self.scenes.values():
            bg_p = scene.get("bg_image_path", "")
            if bg_p and os.path.abspath(bg_p).startswith(old_abs):
                rel = os.path.relpath(bg_p, old_abs)
                scene["bg_image_path"] = os.path.join(new_abs, rel)
            for node in scene.get("nodes", []):
                img_p = node.get("image_path", "")
                if img_p and os.path.abspath(img_p).startswith(old_abs):
                    rel = os.path.relpath(img_p, old_abs)
                    node["image_path"] = os.path.join(new_abs, rel)
                dlg_p = node.get("dialog_file_path", "")
                if dlg_p and os.path.abspath(dlg_p).startswith(old_abs):
                    rel = os.path.relpath(dlg_p, old_abs)
                    node["dialog_file_path"] = os.path.join(new_abs, rel)

    def _find_root_dialog_box(self, node_id: str) -> dict | None:
        """Menelusuri hierarki ke atas hingga menemukan ancestor bertipe dialog_box."""
        curr = self.get_item_by_id(node_id)
        visited = set()
        while curr and curr.get("id") not in visited:
            if curr.get("type") == "dialog_box":
                return curr
            visited.add(curr.get("id"))
            curr = self.get_item_by_id(curr.get("parent_id"))
        return None

    def _sync_dialog_file_for_box(self, box_id: str):
        """Menjadwalkan penulisan file .dialog.json (debounce 350 ms) alih-alih menulis disk setiap perubahan."""
        if not box_id:
            return
        self._dialog_sync_pending.add(box_id)
        self._dialog_sync_timer.start()

    def flush_pending_dialog_files(self):
        """Menulis seluruh file .dialog.json yang tertunda. Dipanggil timer, dan sebelum save/load project."""
        self._dialog_sync_timer.stop()
        pending = list(self._dialog_sync_pending)
        self._dialog_sync_pending.clear()
        for box_id in pending:
            try:
                self._write_dialog_file_for_box(box_id)
            except Exception as exc:  # satu file gagal tidak boleh membatalkan yang lain
                print(f"[DIALOG-SYNC] Gagal menulis file dialog untuk {box_id}: {exc}")

    def _write_dialog_file_for_box(self, box_id: str):
        """Menyinkronkan perubahan node dialog_box beserta seluruh keturunannya jika file .dialog.json ada."""
        box_node = self.get_item_by_id(box_id)
        if not box_node or box_node.get("type") != "dialog_box":
            return

        dlg_path = box_node.get("dialog_file_path", "")
        if not dlg_path or not os.path.exists(dlg_path):
            return

        bundle = [box_node]
        for scene in self.scenes.values():
            nodes = scene.get("nodes", [])
            bundle_ids = {box_id}
            added = True
            while added:
                added = False
                for n in nodes:
                    if n.get("parent_id") in bundle_ids and n.get("id") not in bundle_ids:
                        bundle_ids.add(n["id"])
                        bundle.append(n)
                        added = True

        ensure_dialog_folder_and_file(self.current_assets_dir, bundle)

    def save_to_file(self, file_path: str) -> bool:
        self.flush_pending_dialog_files()
        target_assets_dir = self._derive_assets_dir_for_project(file_path)
        self._migrate_asset_paths(self.current_assets_dir, target_assets_dir)

        if os.path.abspath(self.current_assets_dir) == os.path.abspath(self.temp_workspace_dir):
            shutil.rmtree(self.temp_workspace_dir, ignore_errors=True)

        self.current_assets_dir = target_assets_dir
        self.current_project_path = file_path

        serialized_scenes = copy.deepcopy(self.scenes)
        assets_abs = os.path.abspath(target_assets_dir)
        for scene in serialized_scenes.values():
            bg_p = scene.get("bg_image_path", "")
            if bg_p and os.path.abspath(bg_p).startswith(assets_abs):
                scene["bg_image_path"] = os.path.relpath(bg_p, assets_abs)
            for node in scene.get("nodes", []):
                img_p = node.get("image_path", "")
                if img_p and os.path.abspath(img_p).startswith(assets_abs):
                    node["image_path"] = os.path.relpath(img_p, assets_abs)
                dlg_p = node.get("dialog_file_path", "")
                if dlg_p and os.path.abspath(dlg_p).startswith(assets_abs):
                    node["dialog_file_path"] = os.path.relpath(dlg_p, assets_abs)

        payload = {
            "engine": "NOV Engine",
            "version": "1.0",
            "assets_folder": os.path.basename(target_assets_dir),
            "canvas_width": self.canvas_width,
            "canvas_height": self.canvas_height,
            "active_scene_id": self.active_scene_id,
            "scenes": serialized_scenes,
        }
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)

        self.project_assets_dir_changed.emit(self.current_assets_dir)
        self.project_reloaded.emit()
        return True

    def load_from_file(self, file_path: str) -> bool:
        self._dialog_sync_timer.stop()
        self._dialog_sync_pending.clear()
        with open(file_path, "r", encoding="utf-8") as f:
            payload = json.load(f)

        self._undo_stack.clear()
        self._redo_stack.clear()
        self.current_project_path = file_path

        target_assets_dir = self._derive_assets_dir_for_project(file_path)
        os.makedirs(target_assets_dir, exist_ok=True)
        self.current_assets_dir = target_assets_dir

        scenes = payload.get("scenes", {})
        for scene in scenes.values():
            bg_p = scene.get("bg_image_path", "")
            if bg_p and not os.path.isabs(bg_p):
                scene["bg_image_path"] = os.path.join(target_assets_dir, bg_p)
            for node in scene.get("nodes", []):
                img_p = node.get("image_path", "")
                if img_p and not os.path.isabs(img_p):
                    node["image_path"] = os.path.join(target_assets_dir, img_p)
                dlg_p = node.get("dialog_file_path", "")
                if dlg_p and not os.path.isabs(dlg_p):
                    node["dialog_file_path"] = os.path.join(target_assets_dir, dlg_p)

        active_id = payload.get("active_scene_id")
        if not active_id and scenes:
            active_id = next(iter(scenes.keys()))

        self.project_assets_dir_changed.emit(self.current_assets_dir)

        self._apply_snapshot({
            "scenes": scenes,
            "active_scene_id": active_id,
            "selected_item_id": active_id,
            "canvas_width": payload.get("canvas_width", 1920),
            "canvas_height": payload.get("canvas_height", 1080),
        })
        self._emit_history_state()
        return True

    def init_default_project(self):
        self.add_item("scene", name="Scene 1", record_history=False)

    def get_item_by_id(self, item_id: str) -> dict:
        if not item_id:
            return None
        scenes = self.scenes
        if item_id in scenes:
            return scenes[item_id]

        # Jalur cepat: index selalu diverifikasi terhadap list node yang hidup, jadi tidak pernah basi.
        hit = self._node_lookup.get(item_id)
        if hit is not None:
            scene = scenes.get(hit[0])
            if scene is not None:
                nodes = scene["nodes"]
                if hit[1] < len(nodes) and nodes[hit[1]]["id"] == item_id:
                    return nodes[hit[1]]

        for s_id, scene in scenes.items():
            for idx, node in enumerate(scene["nodes"]):
                if node["id"] == item_id:
                    self._node_lookup[item_id] = (s_id, idx)
                    return node
        self._node_lookup.pop(item_id, None)
        return None

    def find_scene_by_name(self, name: str) -> dict:
        clean = name.strip().lower()
        for scene in self.scenes.values():
            if scene.get("name", "").strip().lower() == clean:
                return scene
        return None

    def update_item_properties(self, item_id: str, updates: dict, record_history: bool = True):
        target = self.get_item_by_id(item_id)
        if not target or not updates:
            return

        has_real_change = any(target.get(k) != v for k, v in updates.items())
        if not has_real_change:
            return

        snapshot_before = self.capture_snapshot() if record_history else None

        old_name = target.get("name", "")
        old_w = int(target.get("width", 0))
        old_h = int(target.get("height", 0))
        target.update(updates)
        new_name = target.get("name", "")

        if target.get("type") == "dialog_box":
            self._sync_dialog_file_for_box(item_id)

        elif target.get("type") == "panel" and (
            target.get("clamp_children") or target.get("role") == "dialog_text_panel"
        ):
            new_w = max(80, int(target.get("width", old_w)))
            new_h = max(60, int(target.get("height", old_h)))
            rx = (new_w / float(old_w)) if old_w > 0 else 1.0
            ry = (new_h / float(old_h)) if old_h > 0 else 1.0

            for scene in self.scenes.values():
                for child in scene.get("nodes", []):
                    if child.get("parent_id") == item_id:
                        if old_w > 0 and old_h > 0 and (new_w != old_w or new_h != old_h):
                            child["x"] = round(int(child.get("x", 0)) * rx)
                            child["y"] = round(int(child.get("y", 0)) * ry)
                            child["width"] = round(int(child.get("width", 120)) * rx)
                            child["height"] = round(int(child.get("height", 40)) * ry)
                        clamp_child_inside_box(child, target)
                        self.node_updated.emit(child)

            root_dialog = self._find_root_dialog_box(item_id)
            if root_dialog:
                self._sync_dialog_file_for_box(root_dialog["id"])

        elif target.get("type") in ("dialog_name", "dialog_text", "single_text_pro", "single_text", "text", "panel"):
            parent_node = self.get_item_by_id(target.get("parent_id"))
            if parent_node and (
                parent_node.get("clamp_children") or parent_node.get("role") == "dialog_text_panel"
            ):
                clamp_child_inside_box(target, parent_node)

            root_dialog = self._find_root_dialog_box(item_id)
            if root_dialog:
                self._sync_dialog_file_for_box(root_dialog["id"])

        if snapshot_before is not None:
            self.push_custom_snapshot(snapshot_before)

        if target.get("type") == "scene" and "name" in updates and old_name != new_name:
            self.scene_renamed.emit(old_name, new_name)

        self.node_updated.emit(target)

    def set_resolution(self, width: int, height: int):
        if (int(width), int(height)) == (self.canvas_width, self.canvas_height):
            return
        snapshot_before = self.capture_snapshot()
        self.canvas_width = int(width)
        self.canvas_height = int(height)
        for scene in self.scenes.values():
            scene["resolution"] = (self.canvas_width, self.canvas_height)
        self.push_custom_snapshot(snapshot_before)
        self.resolution_changed.emit(self.canvas_width, self.canvas_height)

    def add_item(
        self,
        item_type: str,
        name: str = None,
        target_scene_id: str = None,
        record_history: bool = True,
        initial_props: dict = None
    ):
        item_type = item_type.lower().strip()

        if item_type == "scene":
            if name and self.find_scene_by_name(name):
                return self.find_scene_by_name(name)

            snapshot_before = self.capture_snapshot() if record_history else None
            self._scene_counter += 1
            scene_id = f"scene_{uuid.uuid4().hex[:8]}"
            scene_name = name or f"Scene {self._scene_counter}"

            scene_data = create_scene_data(scene_id, scene_name, self.canvas_width, self.canvas_height)
            if initial_props:
                scene_data.update(initial_props)
            self.scenes[scene_id] = scene_data
            self.active_scene_id = scene_id
            self.selected_item_id = scene_id

            if snapshot_before is not None:
                self.push_custom_snapshot(snapshot_before)

            self.scene_created.emit(scene_data)
            self.scene_selected.emit(scene_id)
            self.item_selected.emit(scene_data)
            return scene_data

        scene_id = target_scene_id or self.active_scene_id
        if not scene_id or scene_id not in self.scenes:
            return None

        if item_type == "panel":
            snapshot_before = self.capture_snapshot() if record_history else None
            self._panel_counter += 1
            node_id = f"node_{uuid.uuid4().hex[:8]}"
            node_name = name or f"Panel {self._panel_counter}"
            node_data = create_panel_data(
                node_id, scene_id, node_name, self.canvas_width, self.canvas_height
            )
            if initial_props:
                node_data.update(initial_props)
            self.scenes[scene_id]["nodes"].insert(0, node_data)
            self.selected_item_id = node_data["id"]

            if snapshot_before is not None:
                self.push_custom_snapshot(snapshot_before)

            self.node_added.emit(scene_id, node_data)
            self.item_selected.emit(node_data)
            return node_data

        if item_type == "single_text":
            snapshot_before = self.capture_snapshot() if record_history else None
            self._single_text_counter += 1
            node_id = f"stext_{uuid.uuid4().hex[:8]}"
            node_name = name or f"Text {self._single_text_counter}"
            node_data = create_single_text_data(
                node_id, scene_id, node_name, self.canvas_width, self.canvas_height
            )
            if initial_props:
                node_data.update(initial_props)
            self.scenes[scene_id]["nodes"].insert(0, node_data)
            self.selected_item_id = node_data["id"]

            if snapshot_before is not None:
                self.push_custom_snapshot(snapshot_before)

            self.node_added.emit(scene_id, node_data)
            self.item_selected.emit(node_data)
            return node_data

        if item_type == "single_text_pro":
            snapshot_before = self.capture_snapshot() if record_history else None
            self._single_text_pro_counter += 1
            node_data = create_single_text_pro_data(
                canvas_w=self.canvas_width,
                canvas_h=self.canvas_height,
                count=self._single_text_pro_counter,
                initial_props=initial_props,
            )
            node_data["scene_id"] = scene_id
            node_data["parent_id"] = scene_id
            if name:
                node_data["name"] = name
            self.scenes[scene_id]["nodes"].insert(0, node_data)
            self.selected_item_id = node_data["id"]

            if snapshot_before is not None:
                self.push_custom_snapshot(snapshot_before)

            self.node_added.emit(scene_id, node_data)
            self.item_selected.emit(node_data)
            return node_data

        if item_type in ("dialog", "dialog_box"):
            snapshot_before = self.capture_snapshot() if record_history else None
            self._single_dialog_counter += 1
            node_data = create_single_dialog_data(
                scene_id=scene_id,
                canvas_w=self.canvas_width,
                canvas_h=self.canvas_height,
                count=self._single_dialog_counter,
                initial_props=initial_props,
            )
            if name:
                node_data["name"] = name

            ensure_dialog_folder_and_file(self.current_assets_dir, [node_data])

            self.scenes[scene_id]["nodes"].insert(0, node_data)
            self.selected_item_id = node_data["id"]

            if snapshot_before is not None:
                self.push_custom_snapshot(snapshot_before)

            self.node_added.emit(scene_id, node_data)
            self.item_selected.emit(node_data)
            self.project_assets_dir_changed.emit(self.current_assets_dir)
            return node_data

        if item_type in ("dialog_template", "text", "text_box"):
            snapshot_before = self.capture_snapshot() if record_history else None
            self._dialog_template_counter += 1
            bundle = create_dialog_template_bundle(
                scene_id=scene_id,
                canvas_w=self.canvas_width,
                canvas_h=self.canvas_height,
                count=self._dialog_template_counter,
                initial_props=initial_props,
            )
            parent_box = bundle[0]
            if name:
                parent_box["name"] = name

            # Pastikan Dialog Box Panel berwarna hitam (#000000) dengan opacity 100%
            # dan seluruh child / grandchild (single_text_pro) terhubung & visible
            panel_node = None
            for node in bundle:
                node["scene_id"] = scene_id
                node["visible"] = True
                if node.get("type") == "panel" and (
                    node.get("role") == "dialog_text_panel" or node.get("clamp_children")
                ):
                    panel_node = node
                    node["bg_color"] = "#000000"
                    node["color"] = "#000000"
                    node["opacity"] = 100
                    node["bg_opacity"] = 100
                    node["alpha"] = 255

            if panel_node is not None:
                for node in bundle:
                    if node.get("type") == "single_text_pro" or node.get("role") in ("dialog_name", "dialog_text"):
                        node["parent_id"] = panel_node["id"]
                        node["visible"] = True
                        node["opacity"] = 100
                        clamp_child_inside_box(node, panel_node)

            ensure_dialog_folder_and_file(self.current_assets_dir, bundle)

            # Masukkan ke scene["nodes"] dengan urutan hierarki yang utuh (child dulu, parent di atasnya)
            for node in reversed(bundle):
                self.scenes[scene_id]["nodes"].insert(0, node)
            self.selected_item_id = parent_box["id"]

            if snapshot_before is not None:
                self.push_custom_snapshot(snapshot_before)

            # Pancarkan sinyal untuk seluruh node dalam bundle + nodes_reordered agar Hierarchy & Canvas langsung render
            self.node_added.emit(scene_id, parent_box)
            self.nodes_reordered.emit(scene_id)
            for node in bundle:
                self.node_updated.emit(node)
            self.item_selected.emit(parent_box)
            self.project_assets_dir_changed.emit(self.current_assets_dir)
            return parent_box

        return None

    def sync_scene_tree_structure(self, scene_id: str, ordered_entries: list):
        scene = self.scenes.get(scene_id)
        if not scene:
            return

        snapshot_before = self.capture_snapshot()

        node_lookup = {}
        for s in self.scenes.values():
            for n in s["nodes"]:
                node_lookup[n["id"]] = n

        new_nodes = []
        affected_dialog_ids = set()
        for node_id, parent_id in ordered_entries:
            node = node_lookup.get(node_id)
            if node:
                old_parent_id = node.get("parent_id")
                node["scene_id"] = scene_id
                node["parent_id"] = parent_id
                parent_node = node_lookup.get(parent_id)
                if parent_node and (
                    parent_node.get("clamp_children") or parent_node.get("role") == "dialog_text_panel"
                ):
                    clamp_child_inside_box(node, parent_node)
                new_nodes.append(node)

                if old_parent_id != parent_id:
                    for check_id in (old_parent_id, parent_id, node_id):
                        root_dlg = self._find_root_dialog_box(check_id)
                        if root_dlg:
                            affected_dialog_ids.add(root_dlg["id"])

        scene["nodes"] = new_nodes
        self.push_custom_snapshot(snapshot_before)

        for dlg_id in affected_dialog_ids:
            self._sync_dialog_file_for_box(dlg_id)
            dlg_node = self.get_item_by_id(dlg_id)
            if dlg_node:
                self.node_updated.emit(dlg_node)

        self.nodes_reordered.emit(scene_id)

    def select_item_by_id(self, item_id: str):
        if not item_id:
            self.selected_item_id = None
            self.selection_cleared.emit()
            return

        if item_id in self.scenes:
            self.active_scene_id = item_id
            self.selected_item_id = item_id
            self.scene_selected.emit(item_id)
            self.item_selected.emit(self.scenes[item_id])
            return

        for s_id, scene in self.scenes.items():
            for node in scene["nodes"]:
                if node["id"] == item_id:
                    self.selected_item_id = item_id
                    if self.active_scene_id != s_id:
                        self.active_scene_id = s_id
                        self.scene_selected.emit(s_id)
                    self.item_selected.emit(node)
                    return

    def delete_item(self, item_id: str = None) -> bool:
        target_id = item_id or self.selected_item_id
        if not target_id:
            return False

        snapshot_before = self.capture_snapshot()

        if target_id in self.scenes:
            del self.scenes[target_id]
            if self.selected_item_id == target_id:
                self.selected_item_id = None
            self.push_custom_snapshot(snapshot_before)
            self.item_deleted.emit(target_id, "scene")
            self.selection_cleared.emit()

            if self.active_scene_id == target_id:
                remaining = list(self.scenes.keys())
                if remaining:
                    self.select_item_by_id(remaining[0])
                else:
                    self.active_scene_id = None
                    self.scene_selected.emit("")
            return True

        for s_id, scene in self.scenes.items():
            ids_to_remove = {target_id}
            added = True
            while added:
                added = False
                for n in scene.get("nodes", []):
                    if n.get("parent_id") in ids_to_remove and n["id"] not in ids_to_remove:
                        ids_to_remove.add(n["id"])
                        added = True

            removed_nodes = [n for n in scene.get("nodes", []) if n["id"] in ids_to_remove]
            if removed_nodes:
                scene["nodes"] = [n for n in scene.get("nodes", []) if n["id"] not in ids_to_remove]

                if self.selected_item_id in ids_to_remove:
                    self.selected_item_id = None

                self.push_custom_snapshot(snapshot_before)

                for n in removed_nodes:
                    self.item_deleted.emit(n["id"], n.get("type", "panel"))

                self.nodes_reordered.emit(s_id)
                self.select_item_by_id(s_id)
                return True

        return False

    def notify_node_changed(self, node_data: dict):
        if not node_data:
            return
        item_id = node_data.get("id")
        canonical = self.get_item_by_id(item_id)
        if canonical is not None and canonical is not node_data:
            canonical.update(node_data)
            self.node_updated.emit(canonical)
        else:
            self.node_updated.emit(node_data)