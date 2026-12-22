"""Draws icon.ico: an I-Bell violet tile with a white pointer and a bronze click ring."""
from PIL import Image, ImageDraw

S = 256
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rectangle((8, 8, S - 8, S - 8), fill="#4F2BD1")
d.ellipse((40, 40, 132, 132), outline="#D69A55", width=12)          # click ring
d.ellipse((74, 74, 98, 98), fill="#D69A55")
pointer = [(86, 86), (86, 214), (118, 182), (142, 232), (166, 220), (142, 172), (188, 172)]
d.polygon(pointer, fill="#FFFFFF", outline="#1B1722")
img.save("icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("wrote icon.ico")
