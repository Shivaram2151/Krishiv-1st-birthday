"""5-4-3-2-1 shining countdown: black glittering numbers on white, then a "Happy 1st Birthday Sri Krishiv" reveal.
Renders frames with Pillow/numpy, synthesizes the soundtrack, muxes with ffmpeg.
Usage: python scripts/countdown_video.py [--landscape]   -> public/assets/collage/krishiv-countdown[-landscape].mp4
       python scripts/countdown_video.py [--landscape] 1.0 7.5   -> stills only
"""
import math, subprocess, wave, os, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

LAND = '--landscape' in sys.argv
if LAND: sys.argv.remove('--landscape')
W, H, FPS = (1920, 1080, 30) if LAND else (1080, 1920, 30)
CY = .5 if LAND else .45               # vertical centre of the number
K = 1.25 if LAND else 1                # reveal text is bigger on the wide frame
TY = (.30, .48, .66) if LAND else (.36, .46, .56)   # title / name / date rows
NAME, TITLE, DATE = "Sri Krishiv", "Happy 1st Birthday", "10 Nov 2026"
T0, STEP = 0.6, 1.2                    # first number at 0.6s, one number every 1.2s
TR = T0 + 5 * STEP                     # final burst (6.6s)
DUR = 13.0
OUT = os.path.join(os.path.dirname(__file__), "..", "public", "assets", "collage")
rng = np.random.default_rng(7)         # deterministic sparkles

BG = np.full((H, W, 3), 255, np.float32)
INK = np.array([15, 15, 18], np.float32)
GOLD = np.array([205, 155, 40], np.float32)

def text_mask(txt, size, font="georgiab.ttf"):
    pad = int(size * .35)
    f = ImageFont.truetype("C:/Windows/Fonts/" + font, size)
    l, t, r, b = f.getbbox(txt)
    im = Image.new("L", (r - l + 2*pad, b - t + 2*pad), 0)
    ImageDraw.Draw(im).text((pad - l, pad - t), txt, font=f, fill=255)
    return np.asarray(im, np.float32) / 255, np.asarray(im.filter(ImageFilter.GaussianBlur(size * .06)), np.float32) / 255

GLITTER = rng.random((4000, 3)).astype(np.float32)   # x, y, phase in unit square

def element(m, shadow, t, shine, scale):
    """Black gloss fill + moving diagonal white shine band + twinkling glitter."""
    h, w = m.shape
    v = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    col = (INK + 45*(1 - v)) * np.ones((1, w, 1), np.float32)      # subtle top-lit gradient
    gy, gx = np.mgrid[0:h, 0:w].astype(np.float32)
    band = np.exp(-(((gx + gy*.5) / (w + h*.5) - shine) / .05) ** 2)[..., None]
    col = col + band * (175 - col)          # silver shine, stays darker than the white bg
    px = (GLITTER[:, 0] * (w-1)).astype(int); py = (GLITTER[:, 1] * (h-1)).astype(int)
    tw = np.clip(np.sin(t*9 + GLITTER[:, 2]*40), 0, 1) ** 8
    inside = m[py, px] > .5
    for dx, dy, k in ((0, 0, 1), (1, 0, .5), (-1, 0, .5), (0, 1, .5), (0, -1, .5)):
        col[np.clip(py+dy, 0, h-1)[inside], np.clip(px+dx, 0, w-1)[inside]] += (tw[inside] * k * 255)[:, None]
    img = Image.fromarray(np.dstack([np.clip(col, 0, 255), m*255]).astype(np.uint8), "RGBA")
    sh = Image.fromarray((shadow*255).astype(np.uint8), "L")
    if scale != 1:
        sz = (max(1, int(w*scale)), max(1, int(h*scale)))
        img, sh = img.resize(sz, Image.BILINEAR), sh.resize(sz, Image.BILINEAR)
    return img, sh

def paste(frame, layer, cx, cy, alpha):
    img, sh = layer
    if alpha <= 0: return
    x, y = int(cx - img.width/2), int(cy - img.height/2)
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + img.width, W), min(y + img.height, H)
    if x1 <= x0 or y1 <= y0: return
    s = np.asarray(sh, np.float32)[y0-y:y1-y, x0-x:x1-x, None] / 255 * .35 * alpha
    o = max(4, int(img.height * .015))                                # shadow offset scales with the text
    frame[y0+o:y1+o, x0:x1] *= 1 - s[:frame[y0+o:y1+o].shape[0]]       # soft drop shadow
    src = np.asarray(img, np.float32)[y0-y:y1-y, x0-x:x1-x]
    a = src[..., 3:4] / 255 * alpha
    frame[y0:y1, x0:x1] = frame[y0:y1, x0:x1] * (1-a) + src[..., :3] * a

STAR = np.zeros((41, 41), np.float32)          # 4-point sparkle sprite
for i in range(41):
    STAR[20, i] = STAR[i, 20] = max(0, 1 - abs(i - 20)/20) ** 2
sy, sx = np.mgrid[0:41, 0:41]
STAR = np.maximum(STAR, np.exp(-((sx-20)**2 + (sy-20)**2) / 18))

def star(frame, x, y, size, bright, color=GOLD):
    s = max(3, int(41*size)) | 1
    spr = np.asarray(Image.fromarray((STAR*255).astype(np.uint8)).resize((s, s), Image.BILINEAR), np.float32)/255
    x, y = int(x - s/2), int(y - s/2)
    if x < 0 or y < 0 or x+s >= W or y+s >= H: return
    a = np.clip(spr * bright, 0, 1)[..., None]
    frame[y:y+s, x:x+s] = frame[y:y+s, x:x+s] * (1-a) + color * a

AMBIENT = rng.random((90, 4))                                  # drifting background sparkles
BURSTS = [(T0 + k*STEP, 60) for k in range(5)] + [(TR, 240)]   # (time, count)
BURST_P = [rng.random((n, 3)) for _, n in BURSTS]
CONFETTI = rng.random((200, 5))
CONF_COL = np.array([[230, 170, 40], [240, 90, 140], [60, 150, 230], [90, 190, 110], [20, 20, 20]], np.float32)
NUMS = {n: text_mask(str(n), 620) for n in range(1, 6)}
T_TITLE = text_mask(TITLE, int(94*K), "segoescb.ttf")
T_NAME = text_mask(NAME, int(160*K))
T_DATE = text_mask(DATE, int(64*K), "segoeuib.ttf")

ease = lambda u: 1 - (1-u)**3
def back(u, k=1.7): u = min(max(u, 0), 1); return 1 + (k+1)*(u-1)**3 + k*(u-1)**2

def render(t):
    fr = BG.copy()
    for x, y, ph, sz in AMBIENT:
        star(fr, x*W, ((y - t*.03*(.5+sz)) % 1)*H, .25 + sz*.5, .4 * (.5 + .5*math.sin(t*3 + ph*20)))
    k = int((t - T0) // STEP) if t >= T0 else -1
    if 0 <= k < 5:                                              # countdown number + timer ring
        u = (t - T0 - k*STEP) / STEP
        sc = back(u/.22) if u < .22 else 1 - .25*max(0, (u-.8)/.2)
        al = 1 if u < .8 else 1 - (u-.8)/.2
        ring = Image.new("L", (W, H), 0)
        ImageDraw.Draw(ring).arc((W/2-390, H*CY-390, W/2+390, H*CY+390), -90, -90 + 360*(1-u), fill=255, width=10)
        a = np.asarray(ring.filter(ImageFilter.GaussianBlur(1.5)), np.float32)[..., None]/255 * al
        fr = fr*(1-a) + INK*a
        paste(fr, element(*NUMS[5-k], t, (u-.1)*1.6, sc), W/2, H*CY, al)
    if t >= TR:                                                 # confetti rain
        u = t - TR
        for cx_, cy_, sp, rot, ci in CONFETTI:
            y = (cy_*-.6 + u*(.35 + sp*.3)) * H
            x = int(cx_*W + 30*math.sin(u*3 + rot*9)); w_ = int(10 + 8*abs(math.sin(u*6 + rot*20)))
            if 0 < y < H - 20 and 0 <= x < W-20: fr[int(y):int(y)+16, x:x+w_] = CONF_COL[int(ci*5)]
        shine = (u % 1.6) / 1.6 * 1.6 - .3                      # shine sweeps the words every 1.6s
        paste(fr, element(*T_TITLE, t, shine, back(u/.4)), W/2, H*TY[0], min(1, u/.3))
        if u > .4: paste(fr, element(*T_NAME, t, shine - .2, back((u-.4)/.35)), W/2, H*TY[1], min(1, (u-.4)/.2))
        if u > 1.0: paste(fr, element(*T_DATE, t, shine, 1), W/2, H*TY[2], min(1, (u-1)/.4))
    for (bt, n), P in zip(BURSTS, BURST_P):                     # sparkle bursts
        a = t - bt
        if 0 <= a < 1.2:
            for ang, spd, sz in P:
                d = ease(a/1.2) * (250 + spd*450)
                star(fr, W/2 + math.cos(ang*6.283)*d, H*CY + math.sin(ang*6.283)*d*1.1, .4 + sz*.8, (1 - a/1.2) * 1.4)
    return np.clip(fr, 0, 255).astype(np.uint8)

# ---------- audio ----------
SR = 44100
def tone(f, dur, decay, partials=((1, 1), (2, .35), (4, .12))):
    tt = np.arange(int(SR*dur)) / SR
    return sum(a*np.sin(2*np.pi*f*m*tt) for m, a in partials) * np.exp(-tt*decay)

def song():
    mix = np.zeros(int(SR*DUR))
    def add(at, sig, g=1):
        i = int(at*SR); mix[i:i+len(sig)] += sig[:len(mix)-i] * g
    tt = np.arange(int(SR*TR)) / SR
    add(0, (np.sin(2*np.pi*65.4*tt) + .5*np.sin(2*np.pi*98*tt)) * np.minimum(1, tt/1.5) * .12)   # low drone build
    for k, f in enumerate([523, 587, 659, 698, 784]):                                           # rising dings
        add(T0 + k*STEP, tone(f, 1.0, 5), .5); add(T0 + k*STEP, tone(f*2, .3, 18), .2)
    for f in (523, 659, 784, 1046, 1568):                                                       # final chord
        add(TR, tone(f, 4.0, 1.1), .28)
    for _ in range(70):                                                                         # shimmer
        add(TR + rng.random()*4, tone(2000 + rng.random()*4000, .25, 25, ((1, 1),)), .08)
    hb = [("G4", .75), ("G4", .25), ("A4", 1), ("G4", 1), ("C5", 1), ("B4", 2),
          ("G4", .75), ("G4", .25), ("A4", 1), ("G4", 1), ("D5", 1), ("C5", 2)]                 # Happy Birthday (public domain)
    hz = {"G4": 392, "A4": 440, "B4": 494, "C5": 523, "D5": 587}
    at = TR + 1.0
    for n, b in hb:
        add(at, tone(hz[n]*2, 1.2, 4, ((1, 1), (3, .2))), .45); at += b * .38
    mix /= np.abs(mix).max() / .89
    fade = int(SR*.8); mix[-fade:] *= np.linspace(1, 0, fade)
    path = os.path.join(OUT, "_countdown.wav")
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix*32767).astype(np.int16).tobytes())
    return path

if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    if len(sys.argv) > 1:
        for s in sys.argv[1:]:
            Image.fromarray(render(float(s))).save(os.path.join(OUT, f"_still_{s}.png"))
        sys.exit()
    wav = song()
    out = os.path.join(OUT, "krishiv-countdown-landscape.mp4" if LAND else "krishiv-countdown.mp4")
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out],
                          stdin=subprocess.PIPE)
    for fi in range(int(DUR*FPS)):
        ff.stdin.write(render(fi/FPS).tobytes())
    ff.stdin.close(); ff.wait(); os.remove(wav)
    print("wrote", out)
