# /components/items/dialog_single_item.py
import os
import re
import json
import uuid


def _sanitize_filename(name: str) -> str:
    clean = re.sub(r'[<>:"/\\|?*]+', "_", (name or "Dialog").strip())
    return clean or "Dialog"


def ensure_dialog_folder_and_file(
    assets_dir: str,
    dialog_nodes: list[dict],
) -> str:
    """
    Membuat folder 'Dialog' di dalam assets_dir (yang tampil di Folder Panel),
    lalu menyimpan file .dialog.json untuk node dialog tersebut di dalamnya.
    Mengembalikan path file dialog yang dibuat.
    """
    if not assets_dir or not dialog_nodes:
        return ""

    dialog_folder = os.path.join(assets_dir, "Dialog")
    os.makedirs(dialog_folder, exist_ok=True)

    parent_box = dialog_nodes[0]
    safe_name = _sanitize_filename(parent_box.get("name", "Dialog"))
    file_path = os.path.join(dialog_folder, f"{safe_name}.dialog.json")

    if os.path.exists(file_path):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                existing = json.load(f)
            if existing.get("id") != parent_box.get("id"):
                short_id = parent_box.get("id", uuid.uuid4().hex[:6])[-6:]
                file_path = os.path.join(dialog_folder, f"{safe_name}_{short_id}.dialog.json")
        except Exception:
            pass

    payload = {
        "type": "nov_dialog",
        "id": parent_box.get("id"),
        "name": parent_box.get("name"),
        "nodes": dialog_nodes,
    }
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    parent_box["dialog_file_path"] = file_path
    return file_path


def create_single_dialog_data(
    scene_id: str,
    canvas_w: int = 1920,
    canvas_h: int = 1080,
    count: int = 1,
    initial_props: dict = None,
) -> dict:
    """Membuat root container Dialog (Empty GameObject untuk Sequence murni, tanpa visual box)."""
    box_node = {
        "id": f"dbox_{uuid.uuid4().hex[:8]}",
        "scene_id": scene_id,
        "parent_id": scene_id,
        "name": f"Dialog {count}",
        "type": "dialog_box",
        "is_container": True,
        "empty_object": True,
        "render_box": False,
        "clamp_children": False,
        "visible": True,
        "x": 0,
        "y": 0,
        "width": 0,
        "height": 0,
        "rotation": 0,
        "bg_color": "transparent",
        "border_width": 0,
        "opacity": 0,
        "animations": [],
        "dialog_file_path": "",
    }
    if initial_props:
        box_node.update(initial_props)
    return box_node


def create_single_dialog_bundle(
    scene_id: str,
    canvas_w: int = 1920,
    canvas_h: int = 1080,
    count: int = 1,
    initial_props: dict = None,
) -> list[dict]:
    """
    Membuat paket Single Dialog (logika dialog saja tanpa Character Image & Character Name):
    - Parent: Dialog (type: dialog_box, is_container: True -> wadah Sequence murni)
      └── Child: Dialog Box Panel (type: panel, parent_id: dialog_id -> kotak latar dialog)
            └── Grandchild: Dialogue Text (type: single_text_pro, parent_id: text_panel_id -> terkurung dalam box)
    """
    props = {"name": f"Dialog {count}"}
    if initial_props:
        props.update(initial_props)

    # 1. Parent Container (Empty GameObject untuk Sequence, tidak merender kotak visual)
    dialog_root = create_single_dialog_data(
        scene_id=scene_id,
        canvas_w=canvas_w,
        canvas_h=canvas_h,
        count=count,
        initial_props=props,
    )
    dialog_id = dialog_root["id"]

    # 2. Child: Dialog Box Panel (kotak visual tempat isi teks dialog berada)
    box_w = max(480, round(canvas_w * 0.84))
    box_h = max(160, round(canvas_h * 0.25))
    box_x = max(20, round((canvas_w - box_w) * 0.5))
    box_y = max(40, canvas_h - box_h - round(canvas_h * 0.04))

    text_panel_id = f"dpanel_{uuid.uuid4().hex[:8]}"
    text_panel_node = {
        "id": text_panel_id,
        "scene_id": scene_id,
        "parent_id": dialog_id,
        "name": "Dialog Box Panel",
        "type": "panel",
        "role": "dialog_text_panel",
        "clamp_children": True,
        "visible": True,
        "x": box_x,
        "y": box_y,
        "width": box_w,
        "height": box_h,
        "rotation": 0,
        "bg_color": "#141824",
        "border_color": "#334155",
        "border_width": 2,
        "border_radius": 12,
        "opacity": 92,
        "image_path": "",
        "animations": [],
    }

    # 3. Grandchild: Dialogue Text (berada di dalam Dialog Box Panel)
    pad_x = max(24, round(box_w * 0.03))
    pad_y = max(18, round(box_h * 0.12))

    text_node = {
        "id": f"dtext_{uuid.uuid4().hex[:8]}",
        "scene_id": scene_id,
        "parent_id": text_panel_id,
        "name": "Dialogue Text",
        "type": "single_text_pro",
        "role": "dialog_text",
        "visible": True,
        "x": pad_x,
        "y": pad_y,
        "width": max(200, box_w - pad_x * 2),
        "height": max(60, box_h - pad_y * 2),
        "rotation": 0,
        "text": "Ketik teks dialog di sini...",
        "font_family": "Segoe UI",
        "font_size": max(18, round(canvas_h * 0.022)),
        "bold": False,
        "italic": False,
        "underline": False,
        "align": "left",
        "text_color": "#f1f5f9",
        "text_opacity": 255,
        "hover_enabled": True,
        "hover_color": "#ffd166",
        "typewriter": True,
        "type_speed": 30,
        "animations": [
            {"type": "typewriter", "name": "Typewriter", "speed_ms": 30, "delay_ms": 0}
        ],
    }

    return [dialog_root, text_panel_node, text_node]


__all__ = [
    "ensure_dialog_folder_and_file",
    "create_single_dialog_data",
    "create_single_dialog_bundle",
]