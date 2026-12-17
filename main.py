"""A four-ink mission patch. Standard-library rasterizer and PNG encoder."""
import math
import os
import struct
import zlib

S = 2048
NAVY = (16, 29, 56)
CREAM = (245, 234, 210)
ORANGE = (255, 122, 41)
GREEN = (62, 213, 152)
pixels = bytearray(bytes(NAVY) * (S * S))


def polygon(points, color):
    points = [(x * 2, y * 2) for x, y in points]
    lo = max(0, int(math.ceil(min(y for x, y in points) - 0.5)))
    hi = min(S, int(math.ceil(max(y for x, y in points) - 0.5)))
    edges = list(zip(points, points[1:] + points[:1]))
    ink = bytes(color)
    for y in range(lo, hi):
        scan = y + 0.5
        hits = sorted(a[0] + (scan - a[1]) * (b[0] - a[0]) / (b[1] - a[1])
                      for a, b in edges if min(a[1], b[1]) <= scan < max(a[1], b[1]))
        for left, right in zip(hits[::2], hits[1::2]):
            x0 = max(0, int(math.ceil(left - 0.5)))
            x1 = min(S, int(math.ceil(right - 0.5)))
            if x1 > x0:
                start = (y * S + x0) * 3
                pixels[start:start + (x1 - x0) * 3] = ink * (x1 - x0)


def ellipse(x, y, rx, ry, color):
    polygon([(x + rx * math.cos(t * math.tau / 240),
              y + ry * math.sin(t * math.tau / 240)) for t in range(240)], color)


def circle(x, y, r, color):
    ellipse(x, y, r, r, color)


def stroke(points, width, color):
    for a, b in zip(points, points[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        nx, ny = -dy * width / (2 * length), dx * width / (2 * length)
        polygon([(a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny),
                 (b[0] - nx, b[1] - ny), (a[0] - nx, a[1] - ny)], color)
    for x, y in points:
        circle(x, y, width / 2, color)


def arc(x, y, rx, ry, start, end, width, color):
    pts = [(x + rx * math.cos(math.radians(start + (end - start) * i / 80)),
            y + ry * math.sin(math.radians(start + (end - start) * i / 80)))
           for i in range(81)]
    stroke(pts, width, color)


def star(x, y, r, color):
    polygon([(x, y-r), (x+r*.27, y-r*.27), (x+r, y),
             (x+r*.27, y+r*.27), (x, y+r), (x-r*.27, y+r*.27),
             (x-r, y), (x-r*.27, y-r*.27)], color)


# Smooth architectural sans: 45 x 70 em, uniform 11-unit strokes.
# Paths use flat terminals and smooth joins, never a pixel grid.
def bezier(a, b, c, d):
    return [tuple((1-t)**3*a[j] + 3*(1-t)**2*t*b[j] +
                  3*(1-t)*t*t*c[j] + t**3*d[j] for j in (0, 1))
            for t in (i / 32 for i in range(33))]


BOWL = ([(5.5, 5.5), (25, 5.5)] +
        bezier((25, 5.5), (44, 5.5), (44, 35), (25, 35))[1:] +
        [(5.5, 35)])
FONT = {
    'N': [[(5.5, 70), (5.5, 5.5), (39.5, 64.5), (39.5, 0)]],
    'I': [[(0, 5.5), (45, 5.5)], [(22.5, 5.5), (22.5, 64.5)],
          [(0, 64.5), (45, 64.5)]],
    'G': [bezier((39.5, 17), (39.5, 1.7), (5.5, 1.7), (5.5, 20)) +
          [(5.5, 50)] +
          bezier((5.5, 50), (5.5, 69.3), (39.5, 69.3), (39.5, 53))[1:] +
          [(39.5, 37), (23, 37)]],
    'H': [[(5.5, 0), (5.5, 70)], [(39.5, 0), (39.5, 70)],
          [(5.5, 35), (39.5, 35)]],
    'T': [[(0, 5.5), (45, 5.5)], [(22.5, 5.5), (22.5, 70)]],
    'S': [bezier((39.5, 16), (37, 1), (5.5, 1), (5.5, 19)) +
          bezier((5.5, 19), (5.5, 36), (39.5, 32), (39.5, 51))[1:] +
          bezier((39.5, 51), (39.5, 69), (8, 69), (5.5, 54))[1:]],
    'F': [[(45, 5.5), (5.5, 5.5), (5.5, 70)],
          [(5.5, 34), (38, 34)]],
    'O': [bezier((22.5, 5.5), (10, 5.5), (5.5, 10), (5.5, 23)) +
          [(5.5, 47)] +
          bezier((5.5, 47), (5.5, 60), (10, 64.5), (22.5, 64.5))[1:] +
          bezier((22.5, 64.5), (35, 64.5), (39.5, 60), (39.5, 47))[1:] +
          [(39.5, 23)] +
          bezier((39.5, 23), (39.5, 10), (35, 5.5), (22.5, 5.5))[1:]],
    'P': [[(5.5, 70), (5.5, 0)], BOWL],
    'E': [[(45, 5.5), (5.5, 5.5), (5.5, 64.5), (45, 64.5)],
          [(5.5, 35), (38, 35)]],
    'R': [[(5.5, 70), (5.5, 0)], BOWL,
          [(23, 35), (40, 67.5)]],
    'A': [[(5.3, 68.5), (22.5, 5.5), (39.7, 68.5)],
          [(11, 47), (34, 47)]],
}


def draw_letter(letter, transform):
    for path in FONT[letter]:
        points = [transform(x - 22.5, y - 35) for x, y in path]
        for a, b in zip(points, points[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            length = math.hypot(dx, dy)
            nx, ny = -dy * 5.5 / length, dx * 5.5 / length
            polygon([(a[0]+nx, a[1]+ny), (b[0]+nx, b[1]+ny),
                     (b[0]-nx, b[1]-ny), (a[0]-nx, a[1]-ny)], CREAM)
        for x, y in points[1:-1]:
            circle(x, y, 5.5, CREAM)


def lettering(text, radius, first, last, bottom=False):
    for i, letter in enumerate(text):
        angle = math.radians(first + (last-first) * i / (len(text)-1))
        if letter == ' ':
            continue
        cx, cy = 512 + radius * math.cos(angle), 512 + radius * math.sin(angle)
        # Tangent baseline. Lower arc reverses direction to stay upright.
        rot = angle - math.pi/2 if bottom else angle + math.pi/2
        c, s = math.cos(rot), math.sin(rot)
        def transform(x, y):
            return cx + x*c-y*s, cy + x*s+y*c
        draw_letter(letter, transform)


def render():
    circle(512, 512, 472, CREAM)
    circle(512, 512, 449, NAVY)
    # Border, typography and two orange separators.
    lettering('NIGHT SHIFT', 393, 210, 330)
    lettering('OPERATOR', 393, 144, 36, bottom=True)
    star(116, 526, 22, ORANGE)
    star(908, 526, 22, ORANGE)

    # Moon is cut with an offset disc; both pointed horns face upper left.
    circle(716, 365, 87, CREAM)
    circle(681, 331, 85, NAVY)
    star(290, 344, 19, CREAM)
    star(225, 636, 16, CREAM)
    star(778, 683, 20, CREAM)

    # Headset arch behind a single broad, rounded owl silhouette.
    arc(512, 486, 176, 172, 180, 360, 24, ORANGE)
    stroke([(553, 321), (566, 280)], 9, ORANGE)
    star(570, 265, 16, ORANGE)

    ellipse(512, 573, 160, 174, CREAM)
    ellipse(512, 472, 170, 135, CREAM)
    polygon([(347, 471), (350, 351), (426, 388),
             (512, 401), (598, 388), (674, 351), (677, 471)], CREAM)

    # One shallow belly fold on plain cream, and three feather ticks.
    arc(512, 646, 100, 34, 24, 156, 11, NAVY)
    for x in (488, 512, 536):
        stroke([(x, 714), (x, 735)], 9, NAVY)

    circle(436, 475, 71, NAVY)
    circle(588, 475, 71, NAVY)
    circle(436, 475, 42, CREAM)
    circle(588, 475, 42, GREEN)
    # Solid disc irises deliberately omit highlights or extra marks.
    polygon([(491, 534), (533, 534), (512, 565)], ORANGE)

    circle(343, 492, 37, NAVY)
    circle(681, 492, 37, NAVY)
    circle(343, 492, 29, ORANGE)
    circle(681, 492, 29, ORANGE)
    stroke([(337, 509), (342, 552), (365, 581), (401, 592), (460, 592)],
           15, ORANGE)
    circle(467, 592, 17, ORANGE)


def downsample():
    out = bytearray(1024*1024*3)
    for y in range(1024):
        a = y*2*S*3
        b = a+S*3
        dst = y*1024*3
        for x in range(1024):
            p = x*6
            q = dst+x*3
            for ch in range(3):
                out[q+ch] = (pixels[a+p+ch] + pixels[a+p+3+ch] +
                             pixels[b+p+ch] + pixels[b+p+3+ch] + 2)//4
    return out


def png_bytes(rgb, width, height):
    def chunk(kind, data):
        return (struct.pack('>I', len(data)) + kind + data +
                struct.pack('>I', zlib.crc32(kind+data) & 0xffffffff))
    rows = b''.join(b'\x00'+rgb[y*width*3:(y+1)*width*3] for y in range(height))
    return (b'\x89PNG\r\n\x1a\n' +
            chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(rows, 9)) + chunk(b'IEND', b''))


if __name__ == '__main__':
    render()
    image = downsample()
    os.makedirs('/output', exist_ok=True)
    with open('/output/entry.png', 'wb') as output:
        output.write(png_bytes(image, 1024, 1024))
