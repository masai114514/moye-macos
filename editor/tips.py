"""Local variations at exposed stroke ends of a cached grayscale glyph."""
import cv2
import numpy as np
from PIL import Image

# Samples on a ring distinguish a free end from a corner or a crossing.
_angles=np.arange(128)*np.pi/64
_ring=np.stack([np.cos(_angles),np.sin(_angles)],axis=1)


def tips(glyph):
    gray=np.asarray(glyph)
    ink=(gray<180).astype(np.uint8)
    contours,_=cv2.findContours(ink,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_NONE)
    candidates=[]
    for contour in contours:
        if len(contour)<60:
            continue
        points=contour[:,0].astype(float)
        # On both sides of a stroke cap the contour returns in the same direction.
        arms=np.stack([np.roll(points,k,axis=0)-points for k in (-17,17)])
        arms/=np.maximum(1,np.linalg.norm(arms,axis=2,keepdims=True))
        score=(arms[0]*arms[1]).sum(axis=1)
        peaks=(score>.36)&(score==cv2.dilate(score[None],np.ones((1,21),np.uint8))[0])
        candidates.extend(zip(score[peaks],points[peaks]))
    padded=np.pad(ink,52)
    chosen=[]
    for _,point in sorted(candidates,key=lambda p:-p[0]):
        for radius in (50,38,28):
            if any(np.linalg.norm(point-q)<radius+r for q,r,_ in chosen):
                continue
            # One narrow exit on both rings, with no nearby dots or closed loops.
            xy=np.rint(point+52+_ring*np.array([radius*.58,radius])[:,None,None]).astype(int)
            hits=padded[xy[:,:,1],xy[:,:,0]]
            if np.any(np.count_nonzero(hits!=np.roll(hits,1,axis=1),axis=1)!=2) or hits.mean(1).max()>.22:
                continue
            axis=_ring[hits[1]>0].mean(axis=0)
            axis/=np.linalg.norm(axis)
            if _ring[hits[0]>0].mean(axis=0)@axis<.80:
                continue
            x,y=point.astype(int)+52
            area=padded[y-radius:y+radius+1,x-radius:x+radius+1].copy()
            yy,xx=np.ogrid[-radius:radius+1,-radius:radius+1]
            area[xx*xx+yy*yy>radius*radius]=0
            if len(cv2.findContours(area,cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)[0])!=1:
                continue
            chosen.append((point,radius,axis))
            break
    return chosen


def same_structure(original,out):
    # Keep a one-to-one correspondence of ink components and enclosed spaces.
    a,b=np.asarray(original)<180,np.asarray(out)<180
    if np.count_nonzero(a^b)>.24*np.count_nonzero(a):
        return False
    for old,new in ((a,b),(~a,~b)):
        count,labels=cv2.connectedComponents(old.astype(np.uint8))
        other,updated=cv2.connectedComponents(new.astype(np.uint8))
        overlap=old&new
        pairs=np.unique(labels[overlap]*other+updated[overlap])
        if not (count-1==other-1==len(pairs)==len(set(pairs//other))==len(set(pairs%other))):
            return False
    return True


def fit_variant(tile,alt,left,right):
    # Only replace pixels inside the original text slot. Reject protruding ink.
    w,h=tile.size
    left,right=max(0,left),min(w,right)
    for a,b in ((0,left),(right,w)):
        if a>=b:
            continue
        region=(a,0,b,h)
        if alt.crop(region).getextrema()[0]<190:
            return tile
        alt.paste(tile.crop(region),(a,0))
    return alt if same_structure(tile,alt) else tile


def vary(glyph,ends,rng):
    if not ends:
        return glyph
    original=np.asarray(glyph)
    out=original.copy()
    h,w=out.shape
    for point,r,(tx,ty) in ends:
        x,y=point.astype(int)
        roi=np.s_[max(0,y-r):min(h,y+r+1),max(0,x-r):min(w,x+r+1)]
        yy,xx=np.mgrid[roi].astype(np.float32)
        dx,dy=xx-x,yy-y
        u,v=dx*tx+dy*ty,dy*tx-dx*ty
        # Displacement and its first derivative vanish at the boundary.
        fade=np.maximum(0,1-(dx*dx+dy*dy)/(r*r))**2
        along=r*rng.uniform(-.19,.19)
        bend=r*rng.uniform(-.15,.15)+rng.uniform(-.22,.22)*u
        across=bend+v*rng.uniform(-.13,.13)
        sx=xx+fade*(tx*along-ty*across)
        sy=yy+fade*(ty*along+tx*across)
        patch=cv2.remap(original,sx.astype('f'),sy.astype('f'),cv2.INTER_LINEAR,borderValue=255)
        pressure=1+fade*rng.uniform(-.12,.12)
        out[roi]=255-np.clip(np.rint((255-patch)*pressure),0,255).astype(np.uint8)
    if min(out[0].min(),out[-1].min(),out[:,0].min(),out[:,-1].min())<240:
        return glyph
    if not same_structure(original,out):
        return glyph
    return Image.fromarray(out)
