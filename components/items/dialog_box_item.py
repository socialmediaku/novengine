# /components/items/dialog_box_item.py
import uuid


DEFAULT_DIALOG_BOX_CONTROLS = {
    "prev": {"enabled": True, "label": "Prev"},
    "auto": {"enabled": True, "label": "Auto", "delay_ms": 1800},
    "save": {"enabled": True, "label": "Save"},
    "load": {"enabled": True, "label": "Load"},
    "next": {"enabled": True, "label": "Next"},
}


def create_dialog_box_data(
    scene_id: str,
    canvas_w: int = 1920,
    canvas_h: int = 1080,
    count: int = 1,
    parent_id: str | None = None,
    initial_props: dict | None = None,
) -> dict:
    """
    Dialog Box (`type: "dialog_box"`):
    Bukan Dialog / Sequence (.dialog.json), melainkan komponen kotak visual seperti Panel
    dengan fitur ekstra bawaan: Prev, Auto, Save, Load, dan Next.
    """
    box_w = max(480, round(canvas_w * 0.84))
    box_h = max(160, round(canvas_h * 0.25))
    box_x = max(20, round((canvas_w - box_w) * 0.5))
    box_y = max(40, canvas_h - box_h - round(canvas_h * 0.04))

    controls_cfg = {k: dict(v) for k, v in DEFAULT_DIALOG_BOX_CONTROLS.items()}

    data = {
        "id": f"dbox_{uuid.uuid4().hex[:8]}",
        "scene_id": scene_id,
        "parent_id": parent_id or scene_id,
        "name": f"Dialog Box {count}",
        "type": "dialog_box",
        "role": "dialog_box",
        "clamp_children": True,
        "visible": True,
        "x": box_x,
        "y": box_y,
        "width": box_w,
        "height": box_h,
        "rotation": 0,
        "bg_color": "#000000",
        "border_color": "#334155",
        "border_width": 2,
        "border_radius": 12,
        "opacity": 100,
        "image_path": "",
        "keep_aspect": False,
        # Fitur ekstra khusus Dialog Box (berbeda dari Panel biasa)
        "show_controls": True,
        "controls_position": "top_right",  # top_right | bottom_right
        "auto_delay_ms": 1800,
        "controls": controls_cfg,
        "animations": [],
    }

    if initial_props:
        props_copy = dict(initial_props)
        custom_controls = props_copy.pop("controls", None)
        data.update(props_copy)
        if isinstance(custom_controls, dict):
            for k, v in custom_controls.items():
                if k in data["controls"] and isinstance(v, dict):
                    data["controls"][k].update(v)
                else:
                    data["controls"][k] = v

    return data


__all__ = ["DEFAULT_DIALOG_BOX_CONTROLS", "create_dialog_box_data"]