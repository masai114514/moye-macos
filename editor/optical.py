"""Optical alignment within the existing character slots."""
from PIL import Image,ImageOps


def next_form(orders, char, n, rng):
    # Use every available form once before reshuffling. Avoid immediate repeats.
    if n==1:
        return 0
    if char not in orders:
        order=list(range(1,n))
        rng.shuffle(order)
        order.append(0)
        orders[char]=order
    order=orders[char]
    index=order.pop()
    if not order:
        order.extend(range(n))
        rng.shuffle(order)
        if order[-1]==index:
            order[0],order[-1]=order[-1],order[0]
    return index


def rhythm(rng):
    # Interpolate over a short run so adjacent characters share part of the motion.
    scale=shift=lift=0.
    while True:
        length=rng.randint(2,4)
        ds=(rng.uniform(-1,1)-scale)/length
        dx=(rng.uniform(-1,1)-shift)/length
        dy=(rng.uniform(-1,1)-lift)/length
        for _ in range(length):
            scale+=ds
            shift+=dx
            lift+=dy
            yield scale,shift,lift


def shape(glyph,w,h,lean):
    # A narrow glyph can use a little of its side bearing. Reserve space for lean.
    side=glyph.width
    box=ImageOps.invert(glyph).point(lambda v:255 if v>=16 else 0).getbbox()
    if not box:
        return glyph.resize((w,h))
    margin=max(0,min(box[0],side-box[2])-2)
    skew=lean*min(.055,2*margin/side)
    inset=min(.045*side,margin-abs(skew)*side/2)
    if abs(skew)*side>=1:
        glyph=glyph.transform(glyph.size,Image.Transform.AFFINE,(1,skew,-skew*side/2,0,1,0),
                              Image.Resampling.BILINEAR,fillcolor=255)
    return glyph.resize((w,h),Image.Resampling.LANCZOS,box=(inset,0,side-inset,side))


def position(tile,slot,previous,shift=0):
    # Anchor at the ink bounds, with a small vertical mass correction.
    ink = ImageOps.invert(tile)
    box = ink.point(lambda v:255 if v>=65 else 0).getbbox()
    if not box:
        return 0,0,None
    l,t,r,b=box
    side = tile.height
    center = (slot-l-r)/2
    if previous is not None:
        # Keep a narrow character's neighbours closer while retaining a visible gap.
        center += .56*((slot-side)+.29*side-previous-(center+l))
    dx = max(-l,min(slot-r-1,round(center+shift)))
    weights = list(ink.resize((1,side)).getdata())
    cy = sum((n+.5)*v for n,v in enumerate(weights))/max(sum(weights),1)
    dy = round(.45*(side/2-cy)+.20*(side-t-b)/2)
    return dx, max(-side//16,min(side//16,dy)), slot-r-dx
