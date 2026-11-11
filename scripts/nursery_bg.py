"""Turn the portrait nursery reference into a clean 1080x1920 collage background:
keep the decorations (vine, stars, bunting, teddy, toys, elephant), wipe the baked-in title and 12 frames,
and stretch the empty wall in the middle so it fits a WhatsApp status.
Usage: python scripts/nursery_bg.py   -> public/assets/collage/nursery-bg.jpg
"""
import os
import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.join(os.path.dirname(__file__), "..", "public")
src = Image.open(os.path.join(ROOT, "My First Twelve Months Nursery Collage.png")).convert("RGB")   # 1086x1448
W, H, SPLIT = 1080, 1920, 640          # SPLIT: source row where the wall is cut and pulled apart

# what to wipe, in source pixels (hand-traced around the teddy's arm and the elephant's ear)
erase = Image.new("L", src.size, 0)
dr = ImageDraw.Draw(erase)
dr.rectangle([242, 0, 812, 298], fill=255)                       # title, crown, ribbon
dr.rectangle([812, 88, 868, 298], fill=255)                      # right sunburst / ribbon tail
dr.polygon([(143, 298), (945, 298), (945, 1160), (934, 1172), (924, 1188), (919, 1205), (917, 1250),
            (186, 1250), (180, 1232), (150, 1195), (143, 1180)], fill=255)   # the 12 frames + labels

k = W / src.width
sh = round(src.height * k)
img = np.zeros((H, W, 3), np.float32); known = np.zeros((H, W), np.float32)
s = np.asarray(src.resize((W, sh), Image.LANCZOS), np.float32)
e = np.asarray(erase.resize((W, sh), Image.NEAREST), np.float32) / 255
cut = round(SPLIT * k)
img[:cut] = s[:cut]; known[:cut] = 1 - e[:cut]                    # top part stays at the top
img[H - (sh - cut):] = s[cut:]; known[H - (sh - cut):] = 1 - e[cut:]   # bottom part drops to the bottom

# fill the unknown area with a smooth estimate of the wall, sampled only from plain wall pixels
r, g, b = img[..., 0], img[..., 1], img[..., 2]
wall = known * ((r > 205) & (g > 190) & (b > 165) & (r - b < 55) & (r >= b))
blur = lambda a, rad: cv2.GaussianBlur(a.astype(np.float32), (0, 0), rad)
fill = np.zeros_like(img); done = np.zeros((H, W), np.float32)
for rad in (500, 150, 45):             # coarse first, finer estimates overwrite it where they have data
    wgt = blur(wall, rad)
    est = np.dstack([blur(img[..., c] * wall, rad) for c in range(3)]) / np.maximum(wgt, 1e-4)[..., None]
    a = np.clip(wgt / .08, 0, 1)[..., None] if done.any() else 1
    fill = fill * (1 - a) + est * a; done[:] = 1
soft = np.clip(blur(known, 40) * 2 - 1, 0, 1)                    # wide feather where plain wall meets the fill (hides the seam)...
tight = blur(known, 3)                                           # ...but a tight one around the toys, so they stay crisp
alpha = np.minimum(known, np.where(blur(wall, 6) > .9, soft, tight))[..., None]
out = img * alpha + fill * (1 - alpha)
Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).save(os.path.join(ROOT, "assets", "collage", "nursery-bg.jpg"), quality=92)
