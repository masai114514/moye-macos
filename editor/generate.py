"""Draw on demand from SDT trajectories. Only generated presets are included."""
import cv2
import numpy as np
from ink import render
from writers import dataset


def build_glyphs(writer, chars, folder):
    cv2.setNumThreads(1)
    with dataset(writer) as data:
        index = {c:i for i,c in enumerate(str(data["chars"]))}
        missing = sorted(set(chars) - index.keys())
        if missing:
            raise ValueError("当前字库不支持 " + "".join(missing))
        paths, profile = data["seq"], data["profile"]
    folder.mkdir(parents=True,exist_ok=True)
    for c in chars:
        seq = paths[index[c]]
        anchor = render(seq, profile)
        images = [anchor]
        images.extend(pic for _, pic in variants(seq, profile, anchor, writer, c))
        strip = np.hstack([np.asarray(pic) for pic in images])
        tmp = folder / (c+".tmp.png")
        if not cv2.imwrite(str(tmp), strip):
            raise OSError("写入缓存失败 " + c)
        tmp.replace(folder / (c+".png"))


def mask(img):
    return cv2.threshold(np.asarray(img), 0, 1, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]


def dice(a, b):
    return 2 * (a & b).sum() / (a.sum() + b.sum())


def variants(seq, profile, anchor, writer, char):
    # Compare ink only to this model's own render, never to a held-out scan.
    base = mask(anchor)
    regions = cv2.connectedComponents(base)[0]
    accepted = [base]
    from zlib import crc32
    seed = int(writer) if writer.isdecimal() else crc32(writer.encode())
    for attempt in range(1, 33):
        img = render(seq, profile, seed=[seed, ord(char), attempt])
        candidate = mask(img)
        # Reject accidental splits/joins, large changes and near-duplicates.
        if cv2.connectedComponents(candidate)[0] != regions or dice(base, candidate) < .60:
            continue
        if any(dice(other, candidate) > .90 for other in accepted):
            continue
        accepted.append(candidate)
        yield attempt, img
        if len(accepted) == 4:
            return
    print(f"{writer} {char}: only {len(accepted)-1} variants in 32 attempts", flush=True)


