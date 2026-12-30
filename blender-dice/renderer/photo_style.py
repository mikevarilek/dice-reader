"""Load one local die finish. No Blender or image dependencies."""
import json
from pathlib import Path
import re

PATTERNS = ("solid", "swirl", "marble", "flecks", "border", "transparent")
LIMITS = {"rounding": (.04,.30), "depth": (.004,.06), "scale": (.72,1.10),
          "roughness": (.08,.55), "texture_scale": (.4,3.)}


def load_style(path):
    return validate_style(json.loads(Path(path).read_text(encoding="utf-8-sig")))


def validate_style(style):
    if style["pattern"] not in PATTERNS or style["cue"] not in ("dot", "line", "none"):
        raise ValueError("Unknown finish or orientation cue")
    for key,(low,high) in LIMITS.items():
        if not low <= float(style[key]) <= high:
            raise ValueError(f"{key} must be between {low} and {high}")
        style[key]=float(style[key])
    for name in ("primary","secondary","pigment","wall"):
        if not re.fullmatch("[0-9a-fA-F]{6}",style[name]):
            raise ValueError(f"Invalid color for {name}")
    if not 0 <= style.get("outline", 0) <= .15:
        raise ValueError("Choose an outline between 0 and 0.15 of the numeral height")
    if "cube_detail" in style:
        from face_finish import validate_faces
        validate_faces(style["cube_detail"])
    font=style["font"]
    if not re.fullmatch(r"[\w .-]+\.(ttf|otf)",font,re.I) or not (Path("C:/Windows/Fonts")/font).is_file():
        raise ValueError("Choose an installed Windows font filename")
    return style
