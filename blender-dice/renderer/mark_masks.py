"""Calculate the die silhouette and visible numeral pixels from projected edges."""
import numpy as np


def screen_hull(points):
    """Minimal convex silhouette of the rounded shell, in screen coordinates."""
    def chain(rows):
        out=[]
        for x,y in rows:
            while len(out)>1:
                a,b=out[-2],out[-1]
                if (b[0]-a[0])*(y-a[1])>(b[1]-a[1])*(x-a[0]):
                    break
                out.pop()
            out.append((x,y))
        return out[:-1]
    pts=sorted(map(tuple,points.round(3).tolist()))
    return chain(pts)+chain(reversed(pts))


def fill_glyph(mask, edges, code):
    # Even-odd scanline fill preserves the counters in 4 and 6.
    a, b = edges[:,0], edges[:,1]
    for row in range(max(0, int(edges[:,:,1].min())), min(len(mask), int(edges[:,:,1].max())+1)):
        y = row + .5
        active = (a[:,1] > y) != (b[:,1] > y)
        start, end = a[active], b[active]
        t = (y-start[:,1]) / (end[:,1]-start[:,1])
        xs = np.sort(start[:,0] + (end[:,0]-start[:,0]) * t)
        for x0, x1 in np.ceil(xs - .5).astype(int).reshape(-1,2):
            mask[row, x0:x1] = code


def spans(start, end):
    """Indices and pixel centers covered by half-open screen intervals."""
    start, end = (np.ceil(s - .5).astype(int) for s in (start, end))
    sizes = end - start
    line = np.repeat(np.arange(len(start)), sizes)
    coord = np.arange(len(line)) + (end - sizes.cumsum())[line]
    return line, coord


def scoring_mask(shape, ink, rim, edges):
    """Paint pixels visible from the camera before defocus and sampling.

    Each wall projects to a convex quad. A ray can enter at the lip and hit
    a wall before reaching the paint, especially on foreshortened d4 faces.
    Remove every wall span independently to avoid cancelling overlapping walls.
    """
    visible = np.zeros(shape, dtype=np.uint8)
    fill_glyph(visible, ink[edges], 1)
    walls = np.concatenate((ink[edges], rim[edges[:, ::-1]]), axis=1)
    wall, rows = spans(walls[:, :, 1].min(axis=1), walls[:, :, 1].max(axis=1))
    a = walls[wall]
    b = np.roll(a, -1, axis=1)
    y = rows[:, None] + .5
    crossed = (a[:, :, 1] > y) != (b[:, :, 1] > y)
    dx = b[:, :, 0] - a[:, :, 0]
    dy = b[:, :, 1] - a[:, :, 1]
    t = np.divide(y - a[:, :, 1], dy, out=np.zeros_like(dy), where=crossed)
    x = a[:, :, 0] + t * dx
    left = np.min(x, axis=1, where=crossed, initial=np.inf)
    right = np.max(x, axis=1, where=crossed, initial=-np.inf)
    line, cols = spans(left, right)
    visible[rows[line], cols] = 0
    return visible != 0
