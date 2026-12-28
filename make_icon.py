from PIL import Image, ImageDraw

im = Image.new("RGBA", (512, 512))
p = ImageDraw.Draw(im)
p.rounded_rectangle((4, 4, 508, 508), radius=120, fill="#2365dc")
p.rounded_rectangle(
    (73, 96, 439, 416), radius=54, fill="#15294d", outline="#edf5ff", width=24
)
p.ellipse((283, 151, 369, 237), fill="#ffce68")
p.polygon([(96, 319), (198, 208), (359, 391), (115, 391), (96, 376)], fill="#83b6ff")
p.polygon([(221, 391), (342, 264), (416, 340), (416, 376), (398, 391)], fill="#67ddc1")
im = im.resize((256, 256), Image.Resampling.LANCZOS)
im.save("assets/ImageTool.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
im.save("assets/mark.png")
