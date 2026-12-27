"""A4 paper beneath the finished ink. Keep white glyph tiles transparent."""
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps


class Paper:
    def __init__(self, kind, background, dimensions, size, leading, margin, box=None):
        self.size = size
        self.leading = leading
        self.grid = kind == "grid"
        self.lined = self.grid or kind == "ruled"
        self.pitch = size + leading
        width, height = dimensions
        self.image = Image.new("RGB", dimensions, "white")
        if background:
            with Image.open(background, formats=("PNG","JPEG")) as src:
                src = ImageOps.exif_transpose(src)
                if abs(src.width*height/(src.height*width)-1) > .03:
                    raise ValueError("底图应接近竖版 A4 比例（允许 3% 偏差）")
                layer = src.convert("RGBA").resize(dimensions, Image.Resampling.LANCZOS)
                self.image.paste(layer, mask=layer.getchannel("A"))
            return
        draw = ImageDraw.Draw(self.image)
        left, start, right, bottom = box or (margin,margin,width-margin,height-margin)
        right -= 1
        y = start+size+leading//3
        if kind == "ruled":
            for row in range(y,bottom,self.pitch):
                draw.line((left,row,right,row), fill=(178,205,220))
        if kind == "grid":
            # Interpolate the half steps so odd pitches don't accumulate rounding error.
            color = (210,227,233)
            top = start if box and start!=margin else max(0,y-self.pitch)
            for i in range(1+2*(right-left)//self.pitch):
                x = left+round(i*self.pitch/2)
                draw.line((x,top,x,bottom-1),fill=color)
            for i in range(-2,1+2*(bottom-y-1)//self.pitch):
                row = y+round(i*self.pitch/2)
                if row>=top:
                    draw.line((left,row,right,row),fill=color)

    def snap(self, cursor, height, before=0):
        """Land a text strip just above a rule, with room after the last block."""
        target = cursor+before if cursor else 0
        if not self.lined or self.tall(height) or not cursor:
            return target
        offset = self.size-height+min(self.leading//6,max(0,height-self.size))
        n = round((target-offset)/self.pitch)
        top = offset+n*self.pitch
        earliest = cursor-self.leading+self.leading//3
        if top+self.leading//6 < earliest:
            top += self.pitch
        return max(earliest,top)

    def tall(self, height):
        return height > self.size+self.leading//2

    def compose(self, ink, clear=()):
        result = ImageChops.multiply(self.image, ink.convert("RGB"))
        if self.grid:
            # Keep the grid continuous in whitespace, fading it near dark strokes.
            near = ImageOps.invert(ink.filter(ImageFilter.MinFilter(3)))
            result.paste(ink,mask=near)
        for box in clear:
            result.paste(ink.crop(box), box)
        return result
