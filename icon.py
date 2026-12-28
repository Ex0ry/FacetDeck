from PIL import Image, ImageDraw

im = Image.new("RGBA", (256, 256))
d = ImageDraw.Draw(im)
d.rounded_rectangle((0, 0, 255, 255), 56, "#142339")
d.polygon([(128, 27), (220, 78), (128, 130), (36, 78)], "#a0f4e3")
d.polygon([(36, 89), (123, 139), (123, 234), (36, 183)], "#42c7bb")
d.polygon([(133, 139), (220, 89), (220, 183), (133, 234)], "#258b9c")
d.ellipse((62, 125, 98, 173), "#142339")
im.save("FacetDeck.ico", sizes=[(s, s) for s in [16, 24, 32, 48, 64, 128, 256]])
