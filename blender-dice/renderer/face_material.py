"""Apply measured face colors and trim without altering engraved geometry or labels."""
import math
import numpy as np


def stroke(mask, start, end, radius):
    """Draw one rounded segment. Work only in the segment's bounding box."""
    size = len(mask)
    a, b = np.array([start, end]) * size - .5
    r = radius * size
    left, top = np.maximum(0, np.floor(np.minimum(a, b) - r - 1)).astype(int)
    right, bottom = np.minimum(size, np.ceil(np.maximum(a, b) + r + 2)).astype(int)
    if left >= right or top >= bottom:
        return
    y, x = np.ogrid[top:bottom, left:right]
    dx, dy = b - a
    t = np.clip(((x-a[0])*dx + (y-a[1])*dy) / max(dx*dx + dy*dy, 1e-10), 0, 1)
    distance = np.hypot(x - a[0] - dx*t, y - a[1] - dy*t)
    region = mask[top:bottom, left:right]
    np.maximum(region, np.clip(r + .5 - distance, 0, 1), out=region)


def resin_colors(grid, size):
    grid = np.asarray(grid, dtype=float) / 255
    n = len(grid)
    t = np.clip((np.arange(size) + .5)*n/size - .5, 0, n-1)
    i = np.minimum(t.astype(int), n-2)
    w = (t - i)[:, None]
    rows = grid[:, i]*(1-w) + grid[:, i+1]*w
    return (rows[i]*(1-w[:, None]) + rows[i+1]*w[:, None])**2.2


def weathering(tile, border, wear, value):
    """Small mould variations stay fixed to each face over all poses."""
    rng = np.random.default_rng(76123 + value)
    size = len(border)
    def noise(n):
        t = np.linspace(0, n-1, size)
        i = np.minimum(t.astype(int), n-2)
        w = t-i
        w = w*w*(3-2*w)
        grid = rng.standard_normal((n, n))
        rows = grid[:, i]*(1-w) + grid[:, i+1]*w
        return rows[i]*(1-w[:, None]) + rows[i+1]*w[:, None]

    fine = noise(120)
    grain = .06*noise(26) + .05*fine + .07*noise(size)
    tile[..., :3] *= np.clip(1 + wear*grain[..., None], .65, 1.35)
    # Break the edges of painted trim without moving the true scoring mask.
    y, x = np.indices(border.shape)
    def shifted(axis):
        offset = wear*size*(.003*noise(18) + .002*noise(90))
        return np.clip(np.rint(axis + offset).astype(int), 0, size-1)
    worn = np.clip(.84 + .2*noise(9) + .11*fine, 0, 1)
    return border[shifted(y), shifted(x)] * (1-wear*(1-worn))


def face_tile(size, basis, center, span, marks, outline, trim, face, detail):
    tile = np.zeros((size, size, 4), dtype=np.float32)
    if face:
        tile[..., :3] = resin_colors(face["colors"], size)
        tile[..., 3] = 1
        border = np.zeros((size, size), dtype=float)
        for path in face["lines"]:
            points = np.array(path).reshape(-1, 2) / 100
            for a, b in zip(points, points[1:]):
                stroke(border, a, b, detail["stroke_width"]/2)
        if detail.get("wear"):
            border = weathering(tile, border, detail["wear"], marks[0].mark.value)
        tile[..., :3] += border[..., None]*(trim - tile[..., :3])
    if outline:
        band = np.zeros((size, size), dtype=float)
        for mark in marks:
            xy = (mark.ink - center) @ basis / span + .5
            radius = outline * np.linalg.norm(mark.quad[0] - mark.quad[3]) / span
            for a, b in mark.edges:
                stroke(band, xy[a], xy[b], radius)
        if face:
            tile[..., :3] += band[..., None]*(trim - tile[..., :3])
        else:
            tile[..., :3] = trim
            tile[..., 3] = band
    return tile


def apply_finish(obj, spec, details, resin, style):
    import bpy
    from render_d6 import color
    detail = style.get("cube_detail", {})
    outline = style.get("outline", 0)
    if not outline and not (detail and spec.sides == 6):
        return
    mesh = obj.data
    size = 384 if spec.sides == 6 else 192
    cols = math.ceil(math.sqrt(spec.sides))
    rows = math.ceil(spec.sides / cols)
    atlas = np.zeros((rows*size, cols*size, 4), dtype=np.float32)
    trim = np.array(color(detail.get("trim", style["wall"]))[:3])
    frames = []
    for index, vertices in enumerate(spec.faces):
        marks = [m for m in details if m.face == index]
        mark = marks[0].mark
        basis = np.column_stack([mark.right, -mark.up])
        plane = np.asarray(spec.vertices)[list(vertices)]
        center = plane.mean(axis=0)
        span = 2*np.max(np.abs((plane - center) @ basis))
        face = detail.get("faces", {}).get(str(mark.value)) if spec.sides == 6 else None
        tile = face_tile(size, basis, center, span, marks, outline, trim, face, detail)
        row, col = divmod(index, cols)
        atlas[row*size:(row+1)*size, col*size:(col+1)*size] = tile[::-1]
        frames.append((basis, center, span, row, col))

    # Mesh loops let the two sides of a bevel use their respective face axes.
    uv = mesh.uv_layers.new(name="Face artwork")
    normals = np.asarray(spec.normals)
    coords = np.array([v.co[:] for v in mesh.vertices])
    for poly in mesh.polygons:
        if poly.material_index != 0:
            continue
        index = int(np.argmax(normals @ np.array(poly.normal)))
        basis, center, span, row, col = frames[index]
        xy = (coords[list(poly.vertices)] - center) @ basis / span + .5
        for loop, (u, v) in zip(poly.loop_indices, np.clip(xy, 1/size, 1-1/size)):
            uv.data[loop].uv = ((col+u)/cols, (row+1-v)/rows)

    image = bpy.data.images.new(obj.name + " face finish", cols*size, rows*size,
                                alpha=True, float_buffer=True)
    image.colorspace_settings.name = "Non-Color"
    image.alpha_mode = "CHANNEL_PACKED"
    image.pixels.foreach_set(atlas.ravel())
    image.update()
    image.pack()

    nodes, link = resin.node_tree.nodes, resin.node_tree.links.new
    mapping = nodes.new("ShaderNodeUVMap")
    mapping.uv_map = uv.name
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = image
    link(mapping.outputs["UV"], texture.inputs["Vector"])
    shader = nodes.get("Principled BSDF")
    target = shader.inputs["Base Color"]
    original = target.links[0].from_socket
    mix = nodes.new("ShaderNodeMixRGB")
    mix.label = "Face finish over resin"
    link(original, mix.inputs[1])
    link(texture.outputs["Color"], mix.inputs[2])
    link(texture.outputs["Alpha"], mix.inputs[0])
    link(mix.outputs[0], target)
    mapping.location = (-900, -550)
    texture.location = (-660, -550)
    mix.location = (-250, -180)
