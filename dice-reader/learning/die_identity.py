"""Suggest possible physical IDs for the private review page. Never assign one."""
from collections import Counter, defaultdict
from dataclasses import dataclass

import numpy as np
from PIL import Image


@dataclass
class Appearance:
    body: np.ndarray
    texture: np.ndarray
    ink: np.ndarray
    glyph: np.ndarray
    text: str


def _appearance(frame, die):
    """Sample the resin and the boxed print separately, ignoring the tray corners."""
    x, y, w, h = die["box"]
    if not die["mark"] or not die["text"] or min(w, h) < 24:
        return None
    mx, my, mw, mh = die["mark"]
    if min(mw, mh) < 6:
        return None
    crop = frame.crop((x, y, x+w, y+h)).convert("RGB")
    rgb = np.asarray(crop.resize((72, 72), Image.Resampling.BILINEAR), dtype=float)
    yy, xx = np.mgrid[:72, :72]+.5
    px, py = x+xx*w/72, y+yy*h/72
    shell = (xx-36)**2+(yy-36)**2 < 29**2
    shell &= (px < mx-1) | (px >= mx+mw+1) | (py < my-1) | (py >= my+mh+1)
    if shell.sum() < 300:
        return None
    body = np.median(rgb[shell], axis=0)

    # Compare the distribution of colour changes at two scales. Flecks, broad
    # bands and a plain finish differ even if the median resin colour matches.
    texture = []
    for step in (2, 7):
        distances = []
        for axis in (0, 1):
            pairs = shell & np.roll(shell, step, axis)
            delta = rgb[pairs]-np.roll(rgb, step, axis)[pairs]
            distances.append(np.sqrt(np.mean(delta**2, axis=1)))
        if not any(map(len, distances)):
            return None
        texture.extend(np.percentile(np.concatenate(distances), [60, 85, 95]))

    # Estimate the pigment from the most contrasting pixels. A reflection or
    # featureless patch must not count as a legible numeral by itself.
    mark = crop.crop((mx-x, my-y, mx-x+mw, my-y+mh))
    mark.thumbnail((96, 96), Image.Resampling.BILINEAR)
    pixels = np.asarray(mark, dtype=float)
    contrast = np.linalg.norm(pixels-body, axis=2)
    ink = np.median(pixels[contrast >= np.percentile(contrast, 85)], axis=0)
    if np.linalg.norm(ink-body) < 55:
        return None
    mask = np.linalg.norm(pixels-ink, axis=2) < .75*contrast
    if not .055 < mask.mean() < .88 or mask.sum() < 12:
        return None
    # Principal spreads and fill describe the lettering without fixing its
    # orientation. Only compare glyphs when the printed strings match.
    coords = np.argwhere(mask)
    spread = np.sqrt(np.maximum(0, np.linalg.eigvalsh(np.cov(coords.T))))
    if spread[0] < .5:
        return None
    glyph = np.array([spread[0]/spread[1], mask.sum()/(16*spread.prod()),
                      spread[1]*mw/mark.width/max(w, h)])
    return Appearance(body, np.array(texture), ink, glyph, die["text"])


def _distance(a, b):
    # Manual tolerances in 8-bit colours and dimensionless shape measures.
    # These are conservative sorting rules, never probabilities.
    differences = [np.sqrt(np.mean((a.body-b.body)**2))/34,
                   np.sqrt(np.mean((a.ink-b.ink)**2))/44,
                   np.sqrt(np.mean((a.texture-b.texture)**2))/24]
    if a.text == b.text:
        differences.append(np.max(np.abs(a.glyph-b.glyph)/[.24, .19, .048]))
    return max(differences)


def _suggest(sample, known_set, references):
    if sample is None:
        return None
    ranked = []
    for identity, views in references.items():
        if known_set and identity[0] != known_set:
            continue
        # A view of another number cannot overrule conflicting evidence from
        # the same printed face just because its body colour is closer.
        same_print = [v for v in views if sample.text == v.text]
        distance = min(_distance(sample, v) for v in same_print or views)
        ranked.append((distance, identity, bool(same_print)))
    ranked.sort()
    # Require an absolute match AND a gap to the next physical object.
    if not ranked or ranked[0][0] > 1 or (len(ranked) > 1 and ranked[1][0]-ranked[0][0] < .4):
        return None
    _, (set_id, die_id), same_print = ranked[0]
    if not same_print:
        return None
    evidence = "Body, texture, ink and numeral shape"
    return dict(set=set_id, die_id=die_id, reason=evidence+" resemble an approved view. Check the physical ID.")


def suggest_identities(root, cards):
    """Use only current cards from capture_loop.resolve, which excludes holdouts.

    Ignore old crops, forecasts and other pending views. Suggestions align with
    original die order and never alter the labels a reviewer would approve.
    """
    references = defaultdict(lambda: defaultdict(list))
    queries = []
    types = set()
    for card in cards:
        if card["status"] in ("waiting", "check", "ready"):
            dice = card["labels"]["dice"]
            card["identity_suggestions"] = [None]*len(dice)
            if dice:
                queries.append(card)
                types.update(d["type"] for d in dice if d["mark"])
    if not types:
        return
    for card in cards:
        if card["status"] != "approved" or card.get("destination")=="validation":
            continue
        labels = card["labels"]
        usable = [d for d in labels["dice"] if d.get("die_id") and d["type"] in types and d["mark"]]
        if usable:
            with Image.open(root/card["image"]) as frame:
                for die in usable:
                    appearance = _appearance(frame, die)
                    if appearance is not None:
                        references[die["type"]][die.get("set",labels["set"]), die["die_id"]].append(appearance)

    for card in queries:
        labels = card["labels"]
        if not any(d["type"] in references for d in labels["dice"]):
            continue
        with Image.open(root/card["image"]) as frame:
            matches = [_suggest(_appearance(frame, d), d.get("set",labels["set"]), references.get(d["type"], {}))
                       for d in labels["dice"]]
        # Two similar dice in a single photo cannot both be the same object.
        counts = Counter((m["set"], m["die_id"]) for m in matches if m)
        card["identity_suggestions"] = [
            m if m and counts[m["set"], m["die_id"]] == 1 else None for m in matches]
