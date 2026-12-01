"""Resolution-independent, ordered-dither artwork for the Ace workspace."""
import math
import tkinter as tk

from . import theme as t

BAYER = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)
STEP = 3
INKS = ((36, 31, 27), (29, 36, 27), (27, 34, 41), (33, 29, 40))
DOTS = ((66, 47, 29), (48, 63, 34), (32, 61, 69), (52, 43, 68))
BASE = (26, 27, 30)


def build(parent):
    canvas = tk.Canvas(parent, bg=t.BG, borderwidth=0, highlightthickness=0, height=1)
    pending = None
    image = None

    def draw():
        nonlocal pending, image
        pending = None
        width = (canvas.winfo_width() + STEP - 1) // STEP
        height = (canvas.winfo_height() + STEP - 1) // STEP
        pixels = bytearray()
        for y in range(height):
            vertical = y / height
            for x in range(width):
                horizontal = x / width
                band = 0.87 - 0.3 * math.sin(horizontal * 3.1)
                density = max(0, 1 - abs(vertical - band) / 0.55)
                density *= (0.25 + 0.75 * horizontal)
                color = min(3, int(horizontal * 4))
                threshold = BAYER[y % 4][x % 4] / 16
                pixel = DOTS[color] if density * 0.24 > threshold else INKS[color]
                pixels.extend(pixel if density > threshold else BASE)
        ppm = f"P6\n{width} {height}\n255\n".encode() + pixels
        image = tk.PhotoImage(master=canvas, data=ppm, format="ppm").zoom(STEP)
        canvas.delete("wallpaper")
        canvas.create_image(0, 0, image=image, anchor="nw", tags="wallpaper")

    def schedule(_):
        nonlocal pending
        if pending is not None:
            canvas.after_cancel(pending)
        pending = canvas.after(130, draw)

    canvas.bind("<Configure>", schedule)
    return canvas
