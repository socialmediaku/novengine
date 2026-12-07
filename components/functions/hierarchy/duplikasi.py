# /components/functions/hierarchy/duplikasi.py
import os
import re
import copy
import uuid
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut

from components.items.scene_item import create_scene_data
from components.items.text_pro_item import ensure_dialog_folder_and_file


def _generate_incremented_name(base_name: str, existing_names: set[str]) -> str:
    """
    Menghasilkan nama berurutan yang belum terpakai.
    Contoh:
      - 'Panel 1' -> 'Panel 2' (jika 'Panel 2' sudah ada -> 'Panel 3')
      - 'Scene 1' -> 'Scene 2'
      - 'Dialog 1' -> 'Dialog 2'
      - 'Background' -> 'Background 2'
    """
    clean = (base_name or "Item").strip()
    match = re.match(r"^(.*?)(?:\s+(\d+))$", clean)
    if match:
        prefix = match.group(1).strip()
        num = int(match.group(2)) + 1
    else:
        prefix = clean
        num = 2

    candidate = f"{prefix} {num}"
    while candidate.lower() in existing_names:
        num += 1
        candidate = f"{prefix} {num}"
    return candidate


def _collect_all_dialog_names(manager) -> set[str]:
    names = set()
    for scene in manager.scenes.values():
        for n in scene.get("nodes", []):
            if n.get("type") == "dialog_box":
                names.add(str(n.get("name", "")).strip().lower())
    return names


def _collect_scene_node_names(scene: dict) -> set[str]:
    return {str(n.get("name", "")).strip().lower() for n in scene.get("nodes", [])}


def _collect_all_scene_names(manager) -> set[str]:
    return {str(s.get("name", "")).strip().lower() for s in manager.scenes.values()}


def _new_id_for_type(item_type: str) -> str:
    prefix_map = {
        "scene": "scene",
        "panel": "node",
        "single_text": "stext",
        "single_text_pro": "stpro",
        "dialog_box": "dlg",
    }
    prefix = prefix_map.get(item_type, "node")
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


def _ensure_scene_folder_in_assets(assets_dir: str, scene_name: str):
    """Membuat folder scene di dalam folder aset proyek agar sinkron dengan Explorer/Asset Panel."""
    if not assets_dir or not scene_name:
        return
    safe_name = re.sub(r'[<>:"/\\|?*]', "_", scene_name).strip() or "Scene"
    scenes_root = os.path.join(assets_dir, "scenes")
    if os.path.isdir(scenes_root):
        os.makedirs(os.path.join(scenes_root, safe_name), exist_ok=True)
    else:
        os.makedirs(os.path.join(assets_dir, safe_name), exist_ok=True)


def _clone_subtree_nodes(
    source_nodes: list[dict],
    root_id: str,
    target_scene_id: str,
    target_parent_id: str,
    manager,
    existing_node_names: set[str],
    existing_dialog_names: set[str],
    is_scene_clone: bool = False,
) -> list[dict]:
    """
    Menduplikasi sebuah node beserta seluruh keturunannya (child & grandchild) secara rekursif
    dengan ID baru, penomoran nama otomatis, dan mempertahankan seluruh isi/posisi/teks.
    """
    children_map = {}
    node_by_id = {}
    for n in source_nodes:
        node_by_id[n["id"]] = n
        pid = n.get("parent_id")
        children_map.setdefault(pid, []).append(n)

    root_node = node_by_id.get(root_id)
    if not root_node:
        return []

    cloned_list = []
    created_dialog_bundles = []

    def _visit(orig_node: dict, new_parent_id: str, is_top_root: bool, active_dialog_bundle: list | None):
        cloned = copy.deepcopy(orig_node)
        ntype = cloned.get("type", "panel")
        new_id = _new_id_for_type(ntype)
        cloned["id"] = new_id
        cloned["scene_id"] = target_scene_id
        cloned["parent_id"] = new_parent_id

        orig_name = str(cloned.get("name", "Item"))

        if ntype == "dialog_box":
            new_name = _generate_incremented_name(orig_name, existing_dialog_names)
            existing_dialog_names.add(new_name.lower())
            existing_node_names.add(new_name.lower())
            cloned["name"] = new_name
            cloned.pop("dialog_file_path", None)
            bundle = [cloned]
            created_dialog_bundles.append(bundle)
            current_bundle = bundle
        elif is_top_root and not is_scene_clone:
            new_name = _generate_incremented_name(orig_name, existing_node_names)
            existing_node_names.add(new_name.lower())
            cloned["name"] = new_name
            current_bundle = active_dialog_bundle
            if current_bundle is not None:
                current_bundle.append(cloned)
        else:
            # Child di dalam dialog atau item biasa di dalam scene tetap memakai nama & isi yang sama
            cloned["name"] = orig_name
            existing_node_names.add(orig_name.lower())
            current_bundle = active_dialog_bundle
            if current_bundle is not None:
                current_bundle.append(cloned)

        cloned_list.append(cloned)

        for child in children_map.get(orig_node["id"], []):
            _visit(child, new_id, False, current_bundle)

    _visit(root_node, target_parent_id, True, None)

    for bundle in created_dialog_bundles:
        ensure_dialog_folder_and_file(manager.current_assets_dir, bundle)

    return cloned_list


class HierarchyClipboardController:
    """
    Pengontrol Copy (Ctrl+C) dan Paste (Ctrl+V) untuk Hierarchy Tree.
    Cukup dipanggil sekali di __init__ HierarchyPanel.
    """

    def __init__(self, hierarchy_widget, manager):
        self.tree = hierarchy_widget
        self.manager = manager
        self._copied_item_id = None
        self._copied_item_type = None
        self._copied_scene_id = None
        self._setup_shortcuts()

    def _setup_shortcuts(self):
        self.sc_copy = QShortcut(QKeySequence.Copy, self.tree)
        self.sc_copy.setContext(Qt.WidgetWithChildrenShortcut)
        self.sc_copy.activated.connect(self.copy_selected)

        self.sc_paste = QShortcut(QKeySequence.Paste, self.tree)
        self.sc_paste.setContext(Qt.WidgetWithChildrenShortcut)
        self.sc_paste.activated.connect(self.paste_copied)

    def copy_selected(self) -> bool:
        """Menyalin item atau scene yang sedang dipilih di Hierarchy."""
        target_id = self.manager.selected_item_id
        if not target_id:
            return False

        if target_id in self.manager.scenes:
            self._copied_item_id = target_id
            self._copied_item_type = "scene"
            self._copied_scene_id = target_id
            return True

        for s_id, scene in self.manager.scenes.items():
            for node in scene.get("nodes", []):
                if node["id"] == target_id:
                    self._copied_item_id = target_id
                    self._copied_item_type = node.get("type", "panel")
                    self._copied_scene_id = s_id
                    return True
        return False

    def paste_copied(self):
        """Menduplikasi item atau scene yang sudah disalin (Ctrl+V)."""
        if not self._copied_item_id:
            return None
        return duplicate_hierarchy_item(
            manager=self.manager,
            source_item_id=self._copied_item_id,
            source_scene_id=self._copied_scene_id,
        )


def duplicate_hierarchy_item(manager, source_item_id: str, source_scene_id: str = None):
    """
    Fungsi utama duplikasi item maupun scene beserta seluruh keturunan dan file foldernya.
    Dapat dipanggil dari Ctrl+V maupun menu klik kanan (Duplicate).
    """
    if not source_item_id:
        return None

    # 1. DUPLIKASI SCENE
    if source_item_id in manager.scenes:
        src_scene = manager.scenes[source_item_id]
        snapshot_before = manager.capture_snapshot()

        existing_scene_names = _collect_all_scene_names(manager)
        new_scene_name = _generate_incremented_name(src_scene.get("name", "Scene 1"), existing_scene_names)
        new_scene_id = _new_id_for_type("scene")

        new_scene = create_scene_data(
            new_scene_id,
            new_scene_name,
            int(src_scene.get("resolution", (manager.canvas_width, manager.canvas_height))[0]),
            int(src_scene.get("resolution", (manager.canvas_width, manager.canvas_height))[1]),
        )
        # Salin properti scene (background image, warna, dll.)
        for k, v in src_scene.items():
            if k not in ("id", "name", "nodes"):
                new_scene[k] = copy.deepcopy(v)

        existing_dialog_names = _collect_all_dialog_names(manager)
        existing_node_names = set()
        src_nodes = src_scene.get("nodes", [])

        # Temukan semua top-level node di dalam scene sumber (parent_id == source_item_id)
        top_roots = [n for n in src_nodes if n.get("parent_id") == source_item_id]
        all_cloned_nodes = []
        for root in top_roots:
            cloned_branch = _clone_subtree_nodes(
                source_nodes=src_nodes,
                root_id=root["id"],
                target_scene_id=new_scene_id,
                target_parent_id=new_scene_id,
                manager=manager,
                existing_node_names=existing_node_names,
                existing_dialog_names=existing_dialog_names,
                is_scene_clone=True,
            )
            all_cloned_nodes.extend(cloned_branch)

        new_scene["nodes"] = all_cloned_nodes
        manager.scenes[new_scene_id] = new_scene
        manager.active_scene_id = new_scene_id
        manager.selected_item_id = new_scene_id

        _ensure_scene_folder_in_assets(manager.current_assets_dir, new_scene_name)

        manager.push_custom_snapshot(snapshot_before)
        manager.scene_created.emit(new_scene)
        manager.scene_selected.emit(new_scene_id)
        manager.nodes_reordered.emit(new_scene_id)
        manager.item_selected.emit(new_scene)
        manager.project_assets_dir_changed.emit(manager.current_assets_dir)
        return new_scene

    # 2. DUPLIKASI NODE / ITEM / DIALOG DI DALAM SCENE
    src_scene = manager.scenes.get(source_scene_id) if source_scene_id else None
    src_node = None
    if src_scene:
        src_node = next((n for n in src_scene.get("nodes", []) if n["id"] == source_item_id), None)
    if not src_node:
        for s_id, s in manager.scenes.items():
            found = next((n for n in s.get("nodes", []) if n["id"] == source_item_id), None)
            if found:
                src_scene = s
                src_node = found
                break

    if not src_scene or not src_node:
        return None

    target_scene_id = manager.active_scene_id or src_scene["id"]
    target_scene = manager.scenes.get(target_scene_id)
    if not target_scene:
        return None

    snapshot_before = manager.capture_snapshot()

    # Tentukan parent tujuan (jika paste di scene yang sama, gunakan parent_id asli; jika beda scene, taruh di root scene)
    orig_parent_id = src_node.get("parent_id")
    if target_scene_id == src_scene["id"] and (
        orig_parent_id == target_scene_id or any(n["id"] == orig_parent_id for n in target_scene.get("nodes", []))
    ):
        target_parent_id = orig_parent_id
    else:
        target_parent_id = target_scene_id

    existing_node_names = _collect_scene_node_names(target_scene)
    existing_dialog_names = _collect_all_dialog_names(manager)

    cloned_nodes = _clone_subtree_nodes(
        source_nodes=src_scene.get("nodes", []),
        root_id=src_node["id"],
        target_scene_id=target_scene_id,
        target_parent_id=target_parent_id,
        manager=manager,
        existing_node_names=existing_node_names,
        existing_dialog_names=existing_dialog_names,
        is_scene_clone=False,
    )

    if not cloned_nodes:
        return None

    root_clone = cloned_nodes[0]
    for n in reversed(cloned_nodes):
        target_scene["nodes"].insert(0, n)

    manager.selected_item_id = root_clone["id"]
    manager.push_custom_snapshot(snapshot_before)

    manager.node_added.emit(target_scene_id, root_clone)
    manager.nodes_reordered.emit(target_scene_id)
    for n in cloned_nodes:
        manager.node_updated.emit(n)
    manager.item_selected.emit(root_clone)
    manager.project_assets_dir_changed.emit(manager.current_assets_dir)
    return root_clone