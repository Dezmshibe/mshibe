from PIL import Image, ImageDraw, ImageFont
import os

os.makedirs("static", exist_ok=True)

src = Image.open("logo.png").convert("RGBA")

# Helper: trim white border if present, else keep
def trimmed(im):
    # make white/near-white transparent only for trimming bounds
    gray = im.convert("L")
    bbox = gray.point(lambda x: 0 if x > 245 else 255).getbbox()
    if bbox:
        return im.crop(bbox)
    return im

icon = trimmed(src)

# --- favicon.png (64x64) & apple-touch-icon.png (180x180) ---
def square_icon(im, size):
    canvas = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    im2 = im.copy()
    im2.thumbnail((int(size * 0.86), int(size * 0.86)), Image.LANCZOS)
    x = (size - im2.width) // 2
    y = (size - im2.height) // 2
    canvas.paste(im2, (x, y), im2)
    return canvas

square_icon(icon, 64).save("static/favicon.png")
square_icon(icon, 180).save("static/apple-touch-icon.png")

# --- favicon.ico (multi-size) ---
ico_base = Image.new("RGBA", (256, 256), (255, 255, 255, 0))
im2 = icon.copy()
im2.thumbnail((230, 230), Image.LANCZOS)
ico_base.paste(im2, ((256 - im2.width) // 2, (256 - im2.height) // 2), im2)
ico_base.save(
    "static/favicon.ico",
    format="ICO",
    sizes=[(16, 16), (32, 32), (48, 48), (64, 64)]
)

# --- og-image.png (1200x630 social share card) ---
W, H = 1200, 630
og = Image.new("RGB", (W, H), (255, 255, 255))
draw = ImageDraw.Draw(og)

# soft top gradient bar
for y in range(8):
    c = (16 + y*2, 185 - y*10, 180 - y*10)
    draw.line([(0, y), (W, y)], fill=c)

# logo centered upper-middle
logo = icon.copy()
logo.thumbnail((280, 280), Image.LANCZOS)
og.paste(logo, ((W - logo.width) // 2, 85), logo)

# fonts (Windows paths, with fallback)
def load_font(bold, size):
    candidates = [
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()

f_title = load_font(True, 54)
f_sub   = load_font(False, 28)
f_small = load_font(False, 22)

def center_text(y, text, font, fill):
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    draw.text(((W - tw) // 2, y), text, font=font, fill=fill)

center_text(395, "MSHIBE GROUP", f_title, (17, 24, 39))
center_text(465, "Opportunity Dashboard", f_sub, (79, 70, 229))
center_text(520, "Tenders · Grants · Accelerators · Loans · BPO", f_small, (107, 114, 128))

og.save("static/og-image.png", "PNG")

print("Generated:")
for f in ["favicon.ico", "favicon.png", "apple-touch-icon.png", "og-image.png"]:
    p = os.path.join("static", f)
    print(f"  {p} ({os.path.getsize(p):,} bytes)")