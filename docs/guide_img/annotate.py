import sys, math
from PIL import Image, ImageDraw, ImageFont
S, OUT = sys.argv[1], sys.argv[2]
F = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
Y = (255, 214, 0); K = (0, 0, 0)
def arrow(d, a, b, col=Y, w=4):
    d.line([a, b], fill=K, width=w + 4); d.line([a, b], fill=col, width=w)
    ang = math.atan2(b[1] - a[1], b[0] - a[0]); L = 18
    pts = [b, (b[0] - L * math.cos(ang - 0.45), b[1] - L * math.sin(ang - 0.45)),
              (b[0] - L * math.cos(ang + 0.45), b[1] - L * math.sin(ang + 0.45))]
    d.polygon(pts, fill=col, outline=K)
def badge(d, p, n):
    r = 17; x, y = p
    d.ellipse([x - r - 2, y - r - 2, x + r + 2, y + r + 2], fill=K)
    d.ellipse([x - r, y - r, x + r, y + r], fill=Y)
    t = str(n); w = d.textlength(t, font=F)
    d.text((x - w / 2, y - 13), t, fill=K, font=F)
def box(d, b, col=Y):
    x, y, w, h = b; d.rectangle([x, y, x + w, y + h], outline=K, width=5); d.rectangle([x, y, x + w, y + h], outline=col, width=2)
def make(src, dst, items):
    im = Image.open(src).convert("RGB"); d = ImageDraw.Draw(im)
    for it in items:
        if it.get("box"): box(d, it["box"])
    for it in items:
        if it.get("to"): arrow(d, it["at"], it["to"])
    for it in items: badge(d, it["at"], it["n"])
    im.save(dst, optimize=True)

make(f"{S}/g_replay.png", f"{OUT}/dash_replay.png", [
 dict(n=1, at=(275, 26), to=(300, 26)),
 dict(n=2, at=(600, 70), to=(615, 40)),
 dict(n=3, at=(25, 60), box=(0, 56, 1170, 80)),
 dict(n=4, at=(150, 170), to=(160, 230)),
 dict(n=5, at=(330, 470), to=(380, 415)),
 dict(n=6, at=(300, 320), to=(355, 340)),
 dict(n=7, at=(700, 480), to=(745, 448)),
 dict(n=8, at=(20, 520), box=(20, 535, 1140, 42)),
 dict(n=9, at=(90, 586), to=(62, 600)),
 dict(n=10, at=(390, 586), to=(370, 604)),
 dict(n=11, at=(625, 586), to=(645, 602)),
 dict(n=12, at=(860, 584)),
 dict(n=13, at=(1060, 584)),
 dict(n=14, at=(330, 668), box=(0, 651, 360, 249)),
 dict(n=15, at=(735, 668), box=(372, 655, 400, 245)),
 dict(n=16, at=(1140, 668), box=(776, 655, 390, 245)),
 dict(n=17, at=(1560, 80), box=(1185, 96, 400, 86)),
 dict(n=18, at=(1560, 215), to=(1500, 280)),
 dict(n=19, at=(1560, 700), box=(1171, 680, 429, 220)),
])
make(f"{S}/g_live.png", f"{OUT}/dash_live.png", [
 dict(n=1, at=(560, 70), to=(600, 34)),
 dict(n=2, at=(25, 60), box=(0, 56, 1170, 80)),
 dict(n=3, at=(120, 300), to=(200, 215)),
 dict(n=4, at=(950, 230), to=(880, 260)),
 dict(n=5, at=(470, 430), to=(432, 365)),
 dict(n=6, at=(650, 420), to=(620, 378)),
 dict(n=7, at=(185, 470), box=(0, 460, 168, 190)),
 dict(n=8, at=(640, 478), to=(565, 505)),
 dict(n=9, at=(1150, 470), box=(870, 460, 300, 190)),
 dict(n=10, at=(1000, 680), to=(990, 640)),
 dict(n=11, at=(330, 668), box=(0, 651, 360, 249)),
 dict(n=12, at=(735, 668), box=(372, 655, 400, 245)),
 dict(n=13, at=(1140, 668), box=(776, 655, 390, 245)),
 dict(n=14, at=(1560, 140), to=(1500, 150)),
 dict(n=15, at=(1560, 470), box=(1171, 460, 429, 440)),
])
make(f"{S}/g_results.png", f"{OUT}/dash_results.png", [
 dict(n=1, at=(270, 90), to=(200, 90)),
 dict(n=2, at=(270, 300), to=(160, 300)),
 dict(n=3, at=(250, 196), to=(250, 232)),
 dict(n=4, at=(900, 330), to=(840, 265)),
 dict(n=5, at=(1300, 320), to=(1350, 262)),
])
# close-up of the app-on chart
im = Image.open(f"{S}/g_replay.png").convert("RGB").crop((776, 655, 1166, 900)).resize((780, 490), Image.LANCZOS)
im.save(f"{S}/crop_after.png")
make(f"{S}/crop_after.png", f"{OUT}/dash_chart.png", [
 dict(n=1, at=(200, 27), to=(125, 27)),
 dict(n=2, at=(735, 112), to=(690, 112)),
 dict(n=3, at=(28, 330), to=(58, 300)),
 dict(n=4, at=(110, 385), to=(148, 340)),
 dict(n=5, at=(575, 310), to=(430, 270)),
 dict(n=6, at=(610, 170), to=(545, 196)),
 dict(n=7, at=(205, 165), to=(246, 214)),
 dict(n=8, at=(430, 335), to=(352, 300)),
 dict(n=9, at=(540, 238), to=(492, 245)),
 dict(n=10, at=(755, 440), to=(722, 418)),
 dict(n=11, at=(150, 250), to=(185, 230)),
])
print("ok")
