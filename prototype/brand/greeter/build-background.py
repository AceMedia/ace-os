import math
from pathlib import Path
from random import Random
import struct
import zlib

width, height = 1536, 960
rng = Random(827)
columns = [(rng.uniform(.10, .82), rng.uniform(.10, .45)) for _ in range(width // 22 + 1)]
rows = bytearray()
for y in range(height):
    rows.append(0)
    for x in range(width):
        u, v = x / width, y / height
        radius = math.hypot((u-.5)*1.36, v-.42)
        colour = [14, 13, 21]
        edge = min(1, radius * 1.44)**2
        top = (1 - v)*.48
        palette = (12+u*26, 20-abs(u-.62)*12, 35-u*15)
        for n, tint in enumerate(palette):
            colour[n] += int(edge * tint + top * tint)
        # Keep the entry field region quiet. Thin pixel streams sit outside it.
        start, span = columns[x // 22]
        if (u < .33 or u > .67) and start < v < start+span and x%22 < 3 and y%15 < 10:
            grain = (1 - (v-start)/span) * (0.35 if y%5 else .75)
            for n, tint in enumerate((23, 36, 47) if u < .5 else (50, 23, 45)):
                colour[n] += int(grain*tint)
        if x%4 == 0 and y%4 == 0 and ((x//4 + 3*(y//4))%13) < int(edge*5):
            for n, tint in enumerate((27, 19, 25)):
                colour[n] += tint
        rows.extend(colour)

def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind+data))

path = Path(__file__).with_name("sign-in.png")
path.write_bytes(b"\x89PNG\r\n\x1a\n"
                 + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                 + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))

