"""Contrast-aware taskbar colours for an arbitrary background."""
from . import theme as t


def mix(base, other, weight):
    channels = (round(int(base[i:i+2], 16) * (1 - weight) + int(other[i:i+2], 16) * weight)
                for i in (1, 3, 5))
    return "#" + "".join(f"{channel:02x}" for channel in channels)


def luminance(colour):
    channels = (int(colour[i:i+2], 16) / 255 for i in (1, 3, 5))
    return sum(weight * (value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4)
               for weight, value in zip((0.2126, 0.7152, 0.0722), channels))


def contrast(first, second):
    low, high = sorted((luminance(first), luminance(second)))
    return (high + 0.05) / (low + 0.05)


def readable(surface, preferred, ratio):
    if contrast(surface, preferred) >= ratio:
        return preferred
    ink = max(("#000000", "#ffffff"), key=lambda value: contrast(surface, value))
    for i in range(1, 20):
        tint = mix(preferred, ink, i / 20)
        if contrast(surface, tint) >= ratio:
            return tint
    return ink


def palette(surface):
    ink = readable(surface, "#211d25" if luminance(surface) > 0.18 else "#f2edf4", 4.5)
    hover = mix(surface, ink, 0.10)
    divider = readable(surface, mix(surface, ink, 0.33), 3)
    accent = readable(surface, t.ORANGE, 4.5)
    return surface, ink, hover, divider, accent, readable(accent, "#211d25", 4.5)
