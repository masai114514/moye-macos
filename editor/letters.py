"""Render the writer's extra alphanumeric references through the Chinese pen model."""
from functools import lru_cache
from latin import LATIN
import cv2
import math
import numpy as np
from PIL import Image, ImageOps

from ink import render
from greek import GREEK
from writers import dataset


def offsets(paths):
    """Convert absolute pen samples to the same delta/lift representation as SDT."""
    points = np.vstack(paths)
    seq = np.zeros((len(points), 5))
    seq[:-1, :2] = np.diff(points, axis=0)
    seq[np.cumsum([len(p) for p in paths])-2, 3] = 1
    seq[:-1, 2] = 1 - seq[:-1, 3]
    seq[-1, 4] = 1
    return seq


def lean(paths, slant):
    return [np.asarray(path) @ [[1,0],[-slant,1]] for path in paths]


class Alphabet:
    # A small set of common handwritten alternatives. Coordinates use the same
    # 0..100 reference space as LATIN.FORMS and remain readable at notebook size.
    ALTERNATES = {
        "0": ("48,4 24,9 9,31 6,60 16,88 36,97 54,87 64,62 61,29 48,4",
              "37,4 17,12 7,39 9,70 24,94 45,94 60,73 63,42 51,13 37,4"),
        "1": ("17,15 30,4 31,96", "8,25 25,7 28,96 42,94"),
        "2": ("8,23 17,8 36,4 53,13 59,29 50,47 10,87 8,94 62,93",
              "6,20 20,6 42,7 57,21 53,37 39,53 8,88 60,92"),
        "3": ("9,12 30,5 49,12 55,27 47,41 31,47 46,49 58,63 54,82 39,94 17,94 6,84",
              "8,10 27,5 47,11 54,25 48,39 32,47 47,50 58,64 52,83 36,95 14,91"),
        "4": ("50,4 49,96/47,4 8,62 68,60", "57,5 56,96/52,8 9,59 68,61"),
        "5": ("57,6 16,7 11,43 29,39 48,44 58,58 57,77 45,92 24,96 8,85",
              "52,5 14,8 10,45 31,41 50,49 58,65 51,84 35,95 15,91"),
        "7": ("4,9 35,6 63,5 46,35 31,66 20,98/8,37 47,35", "8,8 64,5 40,38 22,96"),
        "8": ("32,47 15,39 9,23 17,9 34,5 52,12 57,27 49,40 32,47 15,54 8,69 13,86 29,95 47,92 58,79 56,64 47,53 32,47",
              "35,46 18,38 11,23 18,9 35,5 52,13 55,27 47,40 35,46 18,53 10,68 16,85 32,94 48,89 56,76 52,62 42,53 35,46"),
        "A": ("5,96 21,48 38,5 43,5 61,96/13,67 57,63",),
        "C": ("65,16 51,5 32,6 13,20 6,49 10,77 27,93 48,95 65,82",
              "63,19 48,7 30,7 13,25 8,53 17,79 34,93 54,88"),
        "E": ("61,6 11,8 8,94 63,91/10,49 48,47",),
        "M": ("5,96 10,7 15,6 43,69 74,4 79,7 82,96",),
        "I": ("7,6 39,4/23,7 21,94/5,96 42,94", "11,7 35,5/22,7 21,95/9,94 35,92"),
        "P": ("8,7 6,97/6,9 32,4 53,10 61,26 55,42 38,51 7,52",),
        "S": ("59,15 43,6 25,7 11,17 11,32 25,44 48,53 59,66 55,82 39,93 20,93 7,83",
              "57,16 42,6 24,8 12,19 14,34 30,45 49,54 57,67 51,83 35,93 16,90 7,81"),
    }

    # Hand-drawn paths for punctuation and operators that previously fell back
    # to DejaVu text glyphs. Coordinates share the Latin 0..100 reference grid.
    SYMBOL_PATHS = {
        "(": "62,4 47,9 37,22 31,41 31,61 38,81 49,93 63,97",
        ")": "37,4 52,9 62,22 68,41 68,61 61,81 50,93 36,97",
        "[": "62,5 35,5 35,95 62,95",
        "]": "38,5 65,5 65,95 38,95",
        "{": "63,4 49,7 44,17 44,39 31,49 44,54 44,82 49,93 63,96",
        "}": "37,4 51,7 56,17 56,39 69,49 56,54 56,82 51,93 37,96",
        "<": "64,9 30,50 64,91",
        ">": "36,9 70,50 36,91",
        "/": "64,5 34,95",
        "\\": "35,5 65,95",
        "|": "50,3 49,97",
        "-": "22,52 77,49",
        "_": "10,91 89,90",
        "+": "50,17 49,83/18,51 82,49",
        "=": "18,39 82,37/18,63 82,61",
        "*": "50,14 49,87/17,31 81,69/18,70 82,29",
        ".": "48,87 52,88",
        ",": "54,84 48,95 42,99",
        ":": "50,27 51,29/49,76 51,78",
        ";": "51,27 52,29/54,76 48,89 42,94",
        "!": "50,8 49,67/49,88 52,89",
        "?": "17,24 24,11 42,6 59,12 68,25 64,39 52,50 50,66/49,88 52,89",
        "'": "51,8 47,25",
        '"': "35,8 31,25/65,7 61,24",
        "%": "24,24 29,13 38,14 41,24 36,33 27,34 24,24/68,68 73,57 82,58 85,68 80,77 71,78 68,68/73,17 30,84",
        "#": "35,11 27,89/67,9 59,91/13,38 87,35/11,65 85,62",
        "$": "68,18 54,8 37,10 27,21 29,34 42,44 60,53 70,64 67,79 54,90 36,90 23,79/49,3 48,97",
        "×": "23,22 76,78/76,21 22,79",
        "÷": "19,51 81,49/49,19 51,21/49,80 51,82",
        "±": "49,13 48,59/25,36 72,34/24,83 72,81",
        "，": "54,75 49,88 41,94",
        "。": "50,79 44,82 43,88 49,92 55,89 56,83 50,79",
        "、": "40,76 54,94",
        "；": "50,28 51,30/54,76 48,89 42,94",
        "：": "50,28 51,30/49,77 51,79",
        "！": "50,8 49,66/49,87 52,88",
        "？": "17,23 25,11 42,6 59,12 68,25 64,39 52,50 50,66/49,88 52,89",
        "（": "62,4 47,9 37,22 31,41 31,61 38,81 49,93 63,97",
        "）": "37,4 52,9 62,22 68,41 68,61 61,81 50,93 36,97",
        "【": "65,5 35,5 35,95 65,95",
        "】": "35,5 65,5 65,95 35,95",
        "《": "60,8 29,50 60,92/81,8 50,50 81,92",
        "》": "39,8 70,50 39,92/19,8 50,50 19,92",
        "；": "50,28 51,30/54,76 48,89 42,94",
        "…": "20,84 22,85/48,84 50,85/76,84 78,85",
        "°": "50,7 40,11 38,22 46,29 57,26 61,16 55,8 50,7",
    }
    TINY_SYMBOLS = {".", ",", ":", ";", "!", "。", "，", "、", "：", "；", "！"}

    def __init__(self, writer):
        self.slant = {"sdt": .08, "1241": .08, "1250": -.03, "1252": .16}[writer]
        self.paths = {c:lean(lines,self.slant) for c,lines in LATIN.items()}
        self.paths.update(GREEK)
        for char, form in self.SYMBOL_PATHS.items():
            paths = [[tuple(map(int, point.split(','))) for point in stroke.split()]
                     for stroke in form.split('/')]
            self.paths[char] = lean(paths, self.slant)
        self.symbol_paths = {
            char: [[tuple(map(int, point.split(','))) for point in stroke.split()]
                   for stroke in form.split('/')]
            for char, form in self.SYMBOL_PATHS.items()
        }
        self.alternates = {}
        for char, forms in self.ALTERNATES.items():
            self.alternates[char] = []
            for form in forms:
                paths = [[tuple(map(int, point.split(','))) for point in stroke.split()]
                         for stroke in form.split('/')]
                self.alternates[char].append(lean(paths, self.slant))
        with dataset(writer) as data:
            width, density = data["profile"]
        # Latin x-height is much smaller than a Han cell. Compensate for its scale.
        self.width = max(.100, width*1.62)
        self.ink = round(255*(1-density))
        self.writer = 1241 if writer == "sdt" else int(writer)
        self.cache = {}

    def glyph(self, c, advance, height, variant=0):
        key = (c,variant)
        if key not in self.cache:
            alternatives = self.alternates.get(c, ())
            paths = (alternatives[(variant-1) % len(alternatives)]
                     if variant and alternatives else
                     lean(self.paths[c], self.slant) if c in GREEK else self.paths[c])
            if c in self.TINY_SYMBOLS:
                # A lone dot or comma has too little geometric span for the
                # normalized pen-path renderer. Draw it in a full-size cell.
                mask = Image.new("L", (256, 256), 0)
                from PIL import ImageDraw
                d = ImageDraw.Draw(mask)
                if c in (".", "。"):
                    d.ellipse((118, 222, 138, 238), fill=238)
                elif c in (":", "："):
                    d.ellipse((118, 69, 138, 89), fill=238)
                    d.ellipse((118, 188, 138, 208), fill=238)
                elif c in (";", "；"):
                    d.ellipse((118, 68, 138, 88), fill=238)
                    d.line((136, 182, 128, 211, 115, 230), fill=238, width=11)
                elif c in ("!", "！"):
                    d.line((128, 24, 126, 174), fill=238, width=12)
                    d.ellipse((115, 208, 139, 232), fill=238)
                else:
                    d.line((136, 183, 128, 210, 115, 231), fill=238, width=11)
                if variant:
                    mask = self._vary_shape(mask, c, variant)
            elif c in self.symbol_paths:
                # The pen-model renderer normalizes each path by its own bounds.
                # Short bars, dots, and punctuation then inflate to blobs. Draw
                # symbol strokes in a shared 100-unit cell so their actual size
                # and weight stay comparable with the Latin forms.
                scale = 2.56
                width = 12 if c not in self.TINY_SYMBOLS else 7
                if c in ("_", "-", "=", "+", "±", "×", "÷", "*", "#"):
                    width = 11
                hi = Image.new("L", (512, 512), 0)
                from PIL import ImageDraw
                d = ImageDraw.Draw(hi)
                sw = width * 2
                for path in self.symbol_paths[c]:
                    coords = [(round(x*scale*2), round(y*scale*2)) for x,y in path]
                    if len(coords) > 3 and c in ("(", ")", "（", "）", "?", "？"):
                        # Smooth the hand-drawn curves while leaving corners on
                        # brackets and operators crisp enough to read clearly.
                        pts = np.asarray(coords, dtype=np.float32)
                        padded = np.vstack([pts[0], pts, pts[-1]])
                        curve = []
                        for j in range(1, len(padded)-2):
                            p0,p1,p2,p3 = padded[j-1:j+3]
                            for t in np.linspace(0, 1, 9, endpoint=False):
                                t2,t3 = t*t,t*t*t
                                q = .5*((2*p1)+(-p0+p2)*t+(2*p0-5*p1+4*p2-p3)*t2+(-p0+3*p1-3*p2+p3)*t3)
                                curve.append(tuple(np.rint(q).astype(int)))
                        curve.append(tuple(coords[-1]))
                        d.line(curve, fill=238, width=sw, joint="curve")
                    elif len(coords) > 1:
                        d.line(coords, fill=238, width=sw, joint="curve")
                    for px,py in (coords[:1] + coords[-1:]):
                        d.ellipse((px-sw//2, py-sw//2, px+sw//2, py+sw//2), fill=238)
                mask = hi.resize((256,256), Image.Resampling.LANCZOS)
            else:
                # Vary pen motion within the glyph. Keep variant zero as the reference.
                seed = [self.writer, ord(c), variant] if variant else None
                gray = render(offsets(paths), (self.width, .95), seed=seed)
                mask = ImageOps.invert(gray)
            self.cache[key] = mask if c in self.TINY_SYMBOLS else mask.crop(mask.getbbox())
        mask = self.cache[key]
        # Keep the natural aspect ratio within the space reserved by the layout.
        height = max(1, round(height))
        # Do not stretch a simple vertical stroke across a tabular digit cell.
        floor = .22 if c == "1" else .52
        width = np.clip(mask.width*height/mask.height,
                        1 if c in self.symbol_paths else floor*advance, .94*advance)
        # Symbols with a long horizontal or vertical span need proportional
        # fitting. Forcing every glyph to the full line height turns bars into
        # slabs and vertical strokes into heavy blocks.
        if c in self.symbol_paths:
            height = max(1, min(height, round(mask.height * width / mask.width)))
        # Strengthen small subscripts before downsampling. Operate only on this copy.
        if height < 32:
            stroke = max(1, round(mask.height * .45 / height))
            mask = Image.fromarray(cv2.dilate(np.array(mask), np.ones((stroke, stroke), np.uint8)))
        mask = mask.resize((max(1,round(float(width))), height), Image.Resampling.LANCZOS)
        if variant:
            mask = self._vary_shape(mask, c, variant)
        return self._normalize_weight(mask)

    @staticmethod
    def _normalize_weight(mask):
        """Reduce glyph-to-glyph stroke-weight jumps while preserving contours."""
        alpha = np.asarray(mask, dtype=np.float32) / 255.0
        binary = (alpha >= 0.38).astype(np.uint8)
        if not binary.any():
            return mask
        distance = cv2.distanceTransform(binary, cv2.DIST_L2, 3)
        maxima = (distance > 0) & (distance >= cv2.dilate(distance, np.ones((3, 3), np.uint8)) - 1e-4)
        radii = distance[maxima]
        if not radii.size:
            return mask
        target = float(np.clip(mask.height * 0.034, 0.90, 1.12))
        delta = float(target - np.median(radii))
        # Stronger than the first pass, with a firm cap so a thin stroke cannot
        # disappear through erosion or a narrow counter cannot close by dilation.
        amount = min(0.72, abs(delta) * 1.65)
        if amount > 0.025:
            kernel = np.ones((3, 3), np.uint8)
            adjusted = (cv2.dilate(alpha, kernel) if delta > 0 else cv2.erode(alpha, kernel))
            coverage = alpha * (1.0 - amount) + adjusted * amount
        else:
            coverage = alpha
        # Align average opacity per glyph so characters with naturally darker
        # trajectories do not jump out from the rest of a word.
        average = float(coverage[binary > 0].mean())
        gain = float(np.clip(0.78 / max(average, 1e-3), 0.88, 1.12))
        coverage = np.clip(coverage * gain, 0.0, 0.97)
        return Image.fromarray(np.clip(np.rint(coverage * 255), 0, 255).astype(np.uint8))

    def _vary_shape(self, mask, char, variant):
        """Apply a small seeded variation in slant, size and ink weight."""
        w, h = mask.size
        if w < 3 or h < 12:
            return mask
        rng = np.random.default_rng([self.writer, ord(char), int(variant), 913])
        digit = char.isdigit()
        angle = math.radians(rng.uniform(-3.1, 3.1) if digit else rng.uniform(-2.4, 2.4))
        shear = rng.uniform(-0.055, 0.055) if digit else rng.uniform(-0.045, 0.045)
        sx = rng.uniform(0.955, 0.995)
        sy = rng.uniform(0.955, 0.995)
        ca, sa = math.cos(angle), math.sin(angle)
        forward = np.array([[ca, -sa], [sa, ca]]) @ np.array([[1.0, shear], [0.0, 1.0]]) @ np.diag([sx, sy])
        inv = np.linalg.inv(forward)
        cx, cy = (w - 1) / 2.0, (h - 1) / 2.0
        shift = np.array([rng.uniform(-0.7, 0.7), rng.uniform(-0.8, 0.8)])
        offset = np.array([cx, cy]) - inv @ (np.array([cx, cy]) + shift)
        coeffs = (inv[0, 0], inv[0, 1], offset[0], inv[1, 0], inv[1, 1], offset[1])
        varied = mask.transform((w, h), Image.Transform.AFFINE, coeffs,
                                resample=Image.Resampling.BICUBIC, fillcolor=0)
        ink = np.asarray(varied, dtype=np.float32) / 255.0
        gain = rng.uniform(0.92, 1.06)
        gamma = rng.uniform(0.93, 1.08)
        return Image.fromarray(np.clip(np.rint(255.0 * np.power(np.clip(ink * gain, 0.0, 1.0), gamma)),
                                       0, 255).astype(np.uint8))


@lru_cache(maxsize=3)
def alphabet(writer):
    return Alphabet(writer)
