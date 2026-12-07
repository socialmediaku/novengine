# /components/items/single_text_item.py

def create_single_text_data(
    node_id: str,
    scene_id: str,
    name: str,
    canvas_w: int = 1920,
    canvas_h: int = 1080,
    initial_props: dict = None,
) -> dict:
    """Membuat data node Single Text (teks bebas tanpa container/template dialogue box)."""
    w = max(140, round(canvas_w * 0.28))
    h = max(48, round(canvas_h * 0.08))
    x = (canvas_w - w) // 2
    y = (canvas_h - h) // 2

    data = {
        "id": node_id,
        "scene_id": scene_id,
        "parent_id": scene_id,
        "type": "text",
        "name": name,
        "visible": True,
        "x": x,
        "y": y,
        "width": w,
        "height": h,
        "rotation": 0,
        "text": "Teks Baru",
        "font_family": "Segoe UI",
        "font_size": max(24, round(canvas_h * 0.032)),
        "text_color": "#ffffff",
        "text_opacity": 255,
        "bold": False,
        "italic": False,
        "underline": False,
        "align": "left",
        "typewriter": False,
        "type_speed": 30,
        "animations": [],
    }
    if initial_props:
        data.update(initial_props)
    return data


def create_single_text_data_at(
    node_id: str,
    scene_id: str,
    name: str,
    click_x: int,
    click_y: int,
    canvas_w: int = 1920,
    canvas_h: int = 1080,
    initial_props: dict = None,
) -> dict:
    """Membuat data node Single Text tepat pada koordinat klik kanvas."""
    data = create_single_text_data(
        node_id,
        scene_id,
        name,
        canvas_w=canvas_w,
        canvas_h=canvas_h,
        initial_props=initial_props,
    )
    w, h = data["width"], data["height"]
    data["x"] = max(0, min(canvas_w - w, click_x - w // 2))
    data["y"] = max(0, min(canvas_h - h, click_y - h // 2))
    return data