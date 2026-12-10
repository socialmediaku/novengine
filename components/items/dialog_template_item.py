# /components/items/dialog_template_item.py
import uuid
from components.items.dialog_single_item import (
    create_single_dialog_data,
    ensure_dialog_folder_and_file,
)


def create_dialog_template_bundle(
    scene_id: str,
    canvas_w: int = 1920,
    canvas_h: int = 1080,
    count: int = 1,
    initial_props: dict = None,
) -> list[dict]:
    """
    Membuat paket Dialog Template seperti Empty GameObject (wadah Sequence murni):
    - Parent: Dialog Template (type: dialog_box, is_container: True -> tanpa visual box, tanpa batas kurungan child)
      ├── Child 1: Character Image (type: panel, parent_id: dialog_id -> bebas di luar box teks)
      └── Child 2: Dialog Box Panel (type: panel, parent_id: dialog_id -> kotak latar dialog)
            ├── Grandchild 1: Character Name (type: single_text_pro, parent_id: text_panel_id -> terkurung dalam box)
            └── Grandchild 2: Dialogue Text (type: single_text_pro, parent_id: text_panel_id -> terkurung dalam box)
    """
    props = {"name": f"Dialog Template {count}"}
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
    dialog_root.update({
        "is_container": True,
        "empty_object": True,
        "render_box": False,
        "clamp_children": False,
        "x": 0,
        "y": 0,
        "width": 0,
        "height": 0,
        "bg_color": "transparent",
        "border_width": 0,
        "opacity": 0,
        "animations": [],
    })
    dialog_id = dialog_root["id"]

    # 2. Child 1: Character Image Panel (sibling dari Dialog Box Panel, bebas dipindah di layar)
    char_w = max(260, round(canvas_w * 0.28))
    char_h = max(360, round(canvas_h * 0.72))
    char_x = max(40, round((canvas_w - char_w) * 0.5))
    char_y = max(20, canvas_h - char_h)

    char_panel_node = {
        "id": f"dchar_{uuid.uuid4().hex[:8]}",
        "scene_id": scene_id,
        "parent_id": dialog_id,
        "name": "Character Image",
        "type": "panel",
        "role": "dialog_character_panel",
        "visible": True,
        "x": char_x,
        "y": char_y,
        "width": char_w,
        "height": char_h,
        "rotation": 0,
        "bg_color": "#00000000",
        "border_color": "#4da6ff",
        "border_width": 0,
        "border_radius": 0,
        "opacity": 100,
        "image_path": "",
        "keep_aspect": True,
        "animations": [],
    }

    # 3. Child 2: Dialog Box Panel (kotak visual tempat teks nama & isi dialog berada)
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

    # 4. Grandchild 1 & 2: Character Name & Dialogue Text (berada di dalam Dialog Box Panel)
    pad_x = max(24, round(box_w * 0.03))
    pad_y = max(16, round(box_h * 0.10))
    name_h = max(36, round(box_h * 0.24))

    name_node = {
        "id": f"dname_{uuid.uuid4().hex[:8]}",
        "scene_id": scene_id,
        "parent_id": text_panel_id,
        "name": "Character Name",
        "type": "single_text_pro",
        "role": "dialog_name",
        "visible": True,
        "x": pad_x,
        "y": pad_y,
        "width": max(160, round(box_w * 0.35)),
        "height": name_h,
        "rotation": 0,
        "text": "Nama Karakter",
        "font_family": "Segoe UI",
        "font_size": max(20, round(canvas_h * 0.026)),
        "bold": True,
        "italic": False,
        "underline": False,
        "align": "left",
        "text_color": "#4da6ff",
        "text_opacity": 255,
        "hover_enabled": False,
        "hover_color": "#ffd166",
        "typewriter": False,
        "type_speed": 30,
        "animations": [],
    }

    text_y = pad_y + name_h + 8
    text_node = {
        "id": f"dtext_{uuid.uuid4().hex[:8]}",
        "scene_id": scene_id,
        "parent_id": text_panel_id,
        "name": "Dialogue Text",
        "type": "single_text_pro",
        "role": "dialog_text",
        "visible": True,
        "x": pad_x,
        "y": text_y,
        "width": max(200, box_w - pad_x * 2),
        "height": max(60, box_h - text_y - pad_y),
        "rotation": 0,
        "text": "Ketik teks dialog karakter di sini...",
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

    return [dialog_root, char_panel_node, text_panel_node, name_node, text_node]


def create_dialogue_bundle(
    box_id: str,
    name_id: str,
    text_id: str,
    scene_id: str,
    base_name: str,
    canvas_w: int,
    canvas_h: int,
) -> tuple[dict, dict, dict]:
    """Wrapper kompatibilitas untuk pemanggil lama dengan ID eksplisit."""
    nodes = create_dialog_template_bundle(
        scene_id=scene_id,
        canvas_w=canvas_w,
        canvas_h=canvas_h,
        initial_props={"id": box_id, "name": base_name},
    )
    dialog_root, text_panel, name_node, text_node = nodes[0], nodes[2], nodes[3], nodes[4]
    name_node["id"] = name_id
    name_node["parent_id"] = text_panel["id"]
    text_node["id"] = text_id
    text_node["parent_id"] = text_panel["id"]
    return dialog_root, name_node, text_node


__all__ = [
    "create_dialog_template_bundle",
    "create_dialogue_bundle",
    "ensure_dialog_folder_and_file",
]