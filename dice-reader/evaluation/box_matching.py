"""Match synthetic roll boxes without consulting labels, values or confidence."""


def iou(a, b):
    # Keep Blender's fractional coordinates until after measuring overlap.
    x, y, w, h = a
    u, v, m, n = b
    area = max(0, min(x+w, u+m)-max(x, u)) * max(0, min(y+h, v+n)-max(y, v))
    return area / (w*h + m*n - area)


def match_boxes(truth, guesses, *, prediction_key="die_xywh"):
    """Keep the greedy pairing and tie order used by the release replays."""
    edges = ((iou(d["die_xywh"], g[prediction_key]), i, j)
             for i, d in enumerate(truth) for j, g in enumerate(guesses))
    pairs = {}
    used = set()
    for overlap, i, j in sorted(edges, reverse=True):
        if overlap >= .5 and i not in pairs and j not in used:
            pairs[i] = j
            used.add(j)
    return pairs
