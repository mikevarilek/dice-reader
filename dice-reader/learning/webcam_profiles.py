"""Camera views for real training rolls. All variants share one annotation."""
import numpy as np
from PIL import Image, ImageFilter

from augment_camera import capture, stream

# The native slot preserves the original detail even on slower cameras.
MIX = {"1080p": .45, "1440p": .25, "native": .30}
SIZES = {"1080p": (1920, 1080), "1440p": (2560, 1440)}
SEED = 71321


def geometry(p):
    """The delivered sensor determines scale even when Capture saved a tray area."""
    w, h = p["width"], p["height"]
    sensor = p.get("sensor_wh")
    area = p.get("tray_xywh")
    if sensor is None and area is None:
        return w, h, 0, 0
    if not (isinstance(sensor, list) and len(sensor) == 2 and
            all(type(n) is int and n > 0 for n in sensor)):
        raise ValueError("Invalid sensor_wh")
    if area is None:
        area = [0, 0, *sensor]
    if not (isinstance(area, list) and len(area) == 4 and
            all(type(n) is int and n >= 0 for n in area) and area[2:] == [w, h] and
            area[0]+w <= sensor[0] and area[1]+h <= sensor[1]):
        raise ValueError("Invalid tray_xywh for saved frame")
    return (*sensor, *area[:2])


def scale_for(sensor, profile):
    long, short = sorted(sensor[:2], reverse=True)
    w, h = SIZES[profile]
    # Never invent resolution. Maintain aspect ratio and both minimum dimensions.
    return min(1., max(w/long, h/short))


def lens(image, sensor, original_size, rng):
    """Mild corner softness and light falloff without shifting annotation boxes."""
    sw, sh, left, top = sensor
    w, h = image.size
    x = (left+(np.arange(w,dtype="f")+.5)*original_size[0]/w)/sw - .5
    y = (top+(np.arange(h,dtype="f")+.5)*original_size[1]/h)/sh - .5
    radius = 2*(y[:,None]**2+x[None,:]**2)
    mask = Image.fromarray((radius*rng.uniform(45,175)).astype(np.uint8))
    soft = image.filter(ImageFilter.GaussianBlur(rng.uniform(.5,1.2)))
    blurred = Image.composite(soft, image, mask)
    falloff = Image.fromarray((radius*rng.uniform(10,45)).astype(np.uint8))
    return Image.composite(Image.new("RGB", image.size), blurred, falloff)


def simulate(image, sensor, roll, profile, *, restore=True, reference=False):
    # Reuse the sensor simulator at the actual image scale, before cropping.
    # Positives and background from the same roll receive the same transformation.
    rng = stream(SEED, f"{roll}/{profile}")
    scale = scale_for(sensor, profile)
    # Paired empty trays use identical optics and exposure but independent noise.
    other = stream(SEED,f"{roll}/{profile}/empty") if reference else None
    small, settings = capture(image, rng, scale, True, noise_rng=other,
        optics=lambda resized: lens(resized, sensor, image.size, rng))
    # Only training restores coordinates. Replay must test the actual detector size.
    if restore:
        small = small.resize(image.size, Image.Resampling.BICUBIC)
    return small, settings
