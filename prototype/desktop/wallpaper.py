"""Resolution-independent, ordered-dither artwork for the Ace workspace."""
import math
import tkinter as tk

try:
    from PIL import Image, ImageOps, ImageTk
except ImportError:
    Image = ImageOps = ImageTk = None

from . import theme as t, wallpaper_status

PICTURE_FITS = ("Fit", "Fill", "Centre")
PICTURE_LIMIT = 40_000_000
PICTURE_ERRORS = (OSError, ValueError, tk.TclError)
if Image:
    PICTURE_ERRORS += (Image.DecompressionBombError,)

STATUS_POSITIONS = ("Top", "Centre", "Bottom")

BAYER = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)
DENSITIES = {"Fine": 2, "Standard": 3, "Coarse": 5}
INKS = ((36, 31, 27), (29, 36, 27), (27, 34, 41), (33, 29, 40))
DOTS = ((66, 47, 29), (48, 63, 34), (32, 61, 69), (52, 43, 68))
BASE = (26, 27, 30)


def open_picture(path):
    with Image.open(path) as source:
        if source.width * source.height > PICTURE_LIMIT:
            raise ValueError("Choose a wallpaper under 40 megapixels.")
        return ImageOps.exif_transpose(source).convert("RGB")


def picture_for_canvas(canvas, path, size, fit):
    if Image:
        source = open_picture(path)
        if fit == "Fill":
            source = ImageOps.fit(source, size, method=Image.Resampling.LANCZOS)
        elif fit == "Fit":
            source = ImageOps.contain(source, size, method=Image.Resampling.LANCZOS)
        else:
            width, height = min(source.width, size[0]), min(source.height, size[1])
            if (width, height) != source.size:
                left, top = (source.width - width) // 2, (source.height - height) // 2
                source = source.crop((left, top, left + width, top + height))
        return ImageTk.PhotoImage(source, master=canvas)
    source = tk.PhotoImage(master=canvas, file=path)
    ratio = max(1, math.ceil(source.width() / size[0]), math.ceil(source.height() / size[1]))
    return source.subsample(ratio)


def build(parent, appearance, allow_animation=True):
    canvas = tk.Canvas(parent, bg=t.BG, borderwidth=0, highlightthickness=0, height=1)
    pending = None
    image = None
    rendered = None
    refresh_status = None

    shadow_position = None

    def panel_shadow(edge, depth):
        nonlocal shadow_position
        shadow_position = edge, depth
        canvas.delete("panel-shadow")
        width, height = canvas.winfo_width(), canvas.winfo_height()
        for distance, stipple in ((0, "gray50"), (3, "gray25"), (6, "gray12")):
            inset = depth + distance
            bounds = {"left": (inset, 0, inset+3, height),
                      "right": (width-inset-3, 0, width-inset, height),
                      "top": (0, inset, width, inset+3),
                      "bottom": (0, height-inset-3, width, height-inset)}
            canvas.create_rectangle(*bounds[edge], fill="#141218", stipple=stipple,
                                    outline="", state="disabled", tags="panel-shadow")

    def draw():
        nonlocal pending, image, rendered
        pending = None
        if shadow_position:
            panel_shadow(*shadow_position)
        picture = appearance.values["picture"]
        try:
            modified = appearance.picture.stat().st_mtime_ns if picture else None
        except OSError:
            modified = None
        key = (canvas.winfo_width(), canvas.winfo_height(), t.mode,
               appearance.values["dither_density"], appearance.values["picture_fit"], picture, modified)
        if rendered == key:
            return
        rendered = key
        canvas.delete("wallpaper")
        if appearance.values["picture"]:
            try:
                width, height = canvas.winfo_width(), canvas.winfo_height()
                image = picture_for_canvas(canvas, appearance.picture, (width, height),
                                           appearance.values["picture_fit"])
                canvas.create_image(width // 2, height // 2, image=image, tags="wallpaper")
                canvas.tag_lower("wallpaper")
                return
            except PICTURE_ERRORS:
                pass
        step = DENSITIES[appearance.values.get("dither_density", "Standard")]
        width = (canvas.winfo_width() + step - 1) // step
        height = (canvas.winfo_height() + step - 1) // step
        pixels = bytearray()
        light = t.mode == "light"
        base = (243, 240, 244) if light else BASE
        inks = ((229, 214, 195), (221, 229, 204), (204, 224, 229), (221, 209, 235)) if light else INKS
        dots = ((209, 165, 113), (175, 197, 119), (124, 181, 194), (171, 143, 209)) if light else DOTS
        columns = [(0.87 - 0.3 * math.sin(x / width * 3.1), 0.25 + 0.75 * x / width,
                    min(3, x * 4 // width)) for x in range(width)]
        base_pixel = bytes(base)
        ink_pixels = tuple(map(bytes, inks))
        dot_pixels = tuple(map(bytes, dots))
        for y in range(height):
            vertical = y / height
            thresholds = BAYER[y % 4]
            for x, (band, weight, colour) in enumerate(columns):
                density = max(0, 1 - abs(vertical - band) / 0.55) * weight
                threshold = thresholds[x % 4] / 16
                pixel = dot_pixels[colour] if density * 0.24 > threshold else ink_pixels[colour]
                pixels.extend(pixel if density > threshold else base_pixel)
        ppm = f"P6\n{width} {height}\n255\n".encode() + pixels
        image = tk.PhotoImage(master=canvas, data=ppm, format="ppm").zoom(step)
        canvas.delete("wallpaper")
        canvas.create_image(0, 0, image=image, anchor="nw", tags="wallpaper")
        canvas.tag_lower("wallpaper")

    def schedule(_=None):
        nonlocal pending
        if pending is not None:
            canvas.after_cancel(pending)
        pending = canvas.after(130, draw)
        if allow_animation:
            sync_animation()
        if refresh_status is not None:
            refresh_status()

    phase = 0
    sparks = []
    last_colours = None
    animation_timer = None

    def animation_visible():
        return canvas.winfo_viewable() and appearance.values["animated"] and not appearance.values["picture"]

    def sync_animation(_event=None):
        nonlocal animation_timer
        if animation_visible():
            if animation_timer is None:
                animation_timer = canvas.after(110, animate)
        else:
            if animation_timer is not None:
                canvas.after_cancel(animation_timer)
                animation_timer = None
            if sparks:
                canvas.delete("spark")
                sparks.clear()

    def animate():
        nonlocal phase, last_colours, animation_timer
        animation_timer = None
        if animation_visible():
            width, height = canvas.winfo_width(), canvas.winfo_height()
            px = canvas.winfo_pointerx() - canvas.winfo_rootx()
            py = canvas.winfo_pointery() - canvas.winfo_rooty()
            active = 0 <= px < width and 0 <= py < height
            phase += 1
            step = DENSITIES[appearance.values.get("dither_density", "Standard")]
            colours = (t.ORANGE, t.LIME, t.CYAN, t.VIOLET)
            for index in range(48):
                x = ((index * 149 + phase * (2 + index % 3)) % width) // step * step
                y = int(height * (.68 + .18 * math.sin(index + phase / 29))) // step * step
                if active:
                    distance = math.hypot(x - px, y - py)
                    y += int(20 * math.sin(distance / 34 - phase / 3) * max(0, 1 - distance / 300))
                if index == len(sparks):
                    sparks.append(canvas.create_rectangle(0, 0, 0, 0, fill=colours[index % 4],
                                                          outline="", tags="spark"))
                elif colours != last_colours:
                    canvas.itemconfigure(sparks[index], fill=colours[index % 4])
                canvas.coords(sparks[index], x, y, x + step, y + step)
            last_colours = colours
        sync_animation()

    if allow_animation:
        parent.ace_panel_shadow = panel_shadow
        canvas.bind("<Map>", sync_animation, add="+")
        canvas.bind("<Unmap>", sync_animation, add="+")
        refresh_status = wallpaper_status.attach(canvas, appearance)
    canvas.bind("<Configure>", schedule)
    return canvas, schedule
