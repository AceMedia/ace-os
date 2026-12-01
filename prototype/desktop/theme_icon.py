"""The 12-pixel sun and moon from Ace Kit's theme switch."""
import math
import tkinter as tk

# The shapes and the angular pixel pairing match the original Ace Kit theme script.
SHAPES = {
    "light": (
        ".....##.....", ".#...##...#.", "..#......#..", "....####....",
        "...######...", "##.######.##", "##.######.##", "...######...",
        "....####....", "..#......#..", ".#...##...#.", ".....##.....",
    ),
    "dark": (
        "....#####...", "..####......", ".####.......", ".###........",
        "####........", "####........", "####........", ".####.......",
        ".#####....#.", "..#########.", "...#######..", ".....###....",
    ),
}


def pixels(rows):
    points = [(x, y) for y, row in enumerate(rows) for x, cell in enumerate(row) if cell == "#"]
    return sorted(points, key=lambda point: math.atan2(point[1] - 5.5, point[0] - 5.5))


POINTS = {mode: pixels(rows) for mode, rows in SHAPES.items()}


class ThemeIcon:
    def __init__(self, button, mode):
        self.button = button
        self.image = tk.PhotoImage(master=button, width=24, height=24)
        self.mode = mode
        self.pending = None
        self.colour = None

    def draw(self, points, colour):
        self.image.blank()
        for x, y in points:
            x, y = 2 * x, 2 * y
            self.image.put(colour, to=(x, y, x + 2, y + 2))

    def show(self, mode, colour):
        previous, self.mode = self.mode, mode
        self.colour = colour
        self.button.configure(text="Switch to " + ("light" if mode == "dark" else "dark") + " mode")
        if self.pending is not None:
            self.button.after_cancel(self.pending)
            self.pending = None
        if previous == mode:
            self.draw(POINTS[mode], colour)
            return
        old, new = POINTS[previous], POINTS[mode]
        count = max(len(old), len(new))
        pairs = [(old[i * len(old) // count], new[i * len(new) // count]) for i in range(count)]

        def step(index):
            if index == 9:
                self.pending = None
                self.draw(new, self.colour)
                return
            self.draw(((round(ax + (bx - ax) * index / 9), round(ay + (by - ay) * index / 9))
                       for (ax, ay), (bx, by) in pairs), self.colour)
            self.pending = self.button.after(40, step, index + 1)

        step(1)
