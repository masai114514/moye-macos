"""Build a timed pen path from SDT offsets and render it with a variable-width nib."""
import numpy as np
from PIL import Image
SIZE = 256
# Normalized Gaussian, sigma 3, reflect at the ends of each stroke.
kernel = np.exp(-.5*(np.arange(-12,13)/3)**2)
kernel /= kernel.sum()


def strokes(seq):
    # Start at zero. A lift belongs to the point just reached, not the next point.
    stop = np.flatnonzero(seq[:, 4])[0]
    end = seq[:stop]
    xy = np.vstack(([0., 0.], end[:, :2])).cumsum(0)
    edges = np.flatnonzero(end[:, 3]) + 2
    return [s for s in np.split(xy, edges) if len(s)]


def curve(points):
    # Bounded Hermite tangents smooth the path but vanish at sharp reversals.
    delta = np.diff(points, axis=0)
    length = np.linalg.norm(delta, axis=1)
    unit = delta / np.maximum(length[:, None], 1e-6)
    mid = (unit[1:] + unit[:-1]) * np.minimum(length[1:], length[:-1])[:, None] / 2
    tangents = np.vstack((delta[0], mid, delta[-1]))
    chunks = []
    for p, d, m, n, step in zip(points, delta, tangents, tangents[1:], length):
        samples = max(2, int(step*1.4))
        t = np.arange(samples)[:, None] / samples
        chunks.append(p + t*(m + t*(3*d - 2*m - n + t*(m+n-2*d))))
    return np.vstack([*chunks, points[-1]])


def vary(paths, rng):
    # Blend nearby offsets from a 3x3 grid across the whole glyph. Nearby
    # control points move together, including points on different strokes.
    xy = np.vstack(paths)
    span = max(np.ptp(xy, axis=0).max(), 1e-6)
    uv = (xy - (xy.min(0) + xy.max(0))/2) / span
    grid = np.mgrid[-.5:.6:.5, -.5:.6:.5].reshape(2, -1).T
    dist2 = ((uv[:, None] - grid)**2).sum(axis=2)
    weights = np.exp(-dist2 / (2 * .27**2))
    offsets = rng.uniform(-.065, .065, (9, 2))
    moved = xy + span * ((weights / weights.sum(1, keepdims=True)) @ offsets)
    return np.split(moved, np.cumsum([len(p) for p in paths[:-1]]))


def motion(seq, profile, seed=None):
    """Sequences of x, y, radius, optical density and estimated elapsed milliseconds."""
    width, darkness = profile
    paths = strokes(seq)
    rng = None if seed is None else np.random.default_rng(seed)
    if rng is not None:
        paths = vary(paths, rng)
        tempo = rng.uniform(.91, 1.09)
    xy = np.concatenate(paths)
    center = (xy.min(0) + xy.max(0)) / 2
    span = max(np.ptp(xy, axis=0).max(), 1e-6)
    scale = (SIZE - 12) / (1 + 1.5*width)
    time, last = 0., None
    for path in paths:
        p = (path-center) / span * scale + SIZE/2
        if last is not None:
            time += 38 + .43*np.linalg.norm(p[0]-last)
        last = p[-1]
        if len(p) == 1 or np.all(p == p[0]):
            time += 50
            yield np.array([[*p[0], width*scale*.39, darkness, time]])
            continue
        pts = curve(p)
        ds = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        arc = np.r_[0., np.cumsum(ds)]
        # A bend or direction reversal slows the nib. Use a finite window, not pixel noise.
        ids = np.arange(len(pts))
        a, b = np.maximum(0, ids-9), np.minimum(len(pts)-1, ids+9)
        straight = np.linalg.norm(pts[b]-pts[a], axis=1) / np.maximum(arc[b]-arc[a], .01)
        # SDT's displacement is an imperfect speed cue. Smooth it along the
        # normalized glyph and temper extreme gaps.
        lengths = np.linalg.norm(np.diff(p, axis=0), axis=1)
        mid = np.cumsum(lengths) - lengths/2
        step = np.interp(arc, mid * arc[-1]/max(1e-6, lengths.sum()), lengths)
        pace = np.clip((step / 23)**.36, .48, 1.45)
        launch = 1 - .60*np.exp(-arc/13)
        brake = 1 - .30*np.exp((arc-arc[-1])/14)
        speed = (.36 + .78*straight**3) * pace * launch * brake
        # Keep a common rhythm, with independent acceleration and lift on each stroke.
        taper = 21
        if rng is not None:
            entry, exit_speed = rng.uniform(.87, 1.13, 2)
            speed *= tempo * (entry + (exit_speed - entry) * arc / arc[-1])
            taper = rng.uniform(15, 27)
        times = time + np.r_[0., np.cumsum(2*ds / (speed[1:]+speed[:-1]))]
        # Slow turns deepen the ink. Pressure eases off before the tip leaves
        # the paper; short dots keep a firm footprint.
        release = .79 * min(1., arc[-1]/60)
        contact = (1 - .28*np.exp(-arc/7)) * (1 - release*np.exp((arc-arc[-1])/taper))
        pressure = np.convolve(np.pad(contact * np.clip(1.31 - .31*speed, .68, 1.2), 12, mode="symmetric"), kernel, "valid")
        radius = width * scale * .49 * pressure
        depth = np.minimum(.97, darkness * (.53 + .46*pressure))
        time = times[-1]
        yield np.column_stack([pts, radius, depth, times])


def render(seq, profile, seed=None):
    ink = np.zeros((SIZE, SIZE), np.float32)
    y, x = np.ogrid[:SIZE, :SIZE]
    for path in motion(seq, profile, seed):
        layer = np.zeros_like(ink)
        for u, v, radius, depth, _ in path:
            reach = radius*1.35 + 1
            i, j = max(0, int(v-reach)), int(v+reach)+1
            k, l = max(0, int(u-reach)), int(u+reach)+1
            dist = np.hypot(x[:, k:l]-u, y[i:j]-v)
            alpha = np.clip(.5 + (radius-dist)/max(1., .55*radius), 0., 1.) * depth
            np.maximum(layer[i:j,k:l], alpha, out=layer[i:j,k:l])
        # New contact can leave a little extra ink at a crossing.
        ink = np.maximum(ink, layer) + .19*np.minimum(ink, layer)*(1-np.maximum(ink, layer))
    return Image.fromarray(np.rint(255*(1-ink)).astype(np.uint8))
