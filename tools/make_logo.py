"""Draws the ShutterShuttle logo (a camera zooming along on speed lines) into shuttershuttle/assets.

Run once after changing the design:  python tools/make_logo.py   (needs Pillow)
"""

import os

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "..", "shuttershuttle", "assets")
S = 1024  # draw big, then shrink for smooth edges

AMBER_TOP = (251, 191, 36)
AMBER_BOTTOM = (234, 88, 12)
INK = (31, 41, 55)
CREAM = (255, 248, 238)


def draw() -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    # Rounded-square badge with a vertical sunset gradient
    grad = Image.new("RGBA", (S, S))
    gd = ImageDraw.Draw(grad)
    for y in range(S):
        t = y / (S - 1)
        gd.line([(0, y), (S, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(AMBER_TOP, AMBER_BOTTOM)) + (255,))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([24, 24, S - 24, S - 24], radius=220, fill=255)
    img.paste(grad, (0, 0), mask)

    d = ImageDraw.Draw(img)

    # Speed lines trailing behind the camera
    for y, x0, length in ((430, 110, 210), (540, 70, 250), (650, 130, 190)):
        d.rounded_rectangle([x0, y - 26, x0 + length, y + 26], radius=26, fill=CREAM)

    # Camera body, tilted slightly forward by drawing on its own layer and rotating
    cam = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    cd = ImageDraw.Draw(cam)
    cd.rounded_rectangle([340, 360, 900, 760], radius=80, fill=CREAM)          # body
    cd.rounded_rectangle([470, 290, 660, 400], radius=40, fill=CREAM)          # viewfinder hump
    cd.ellipse([500, 430, 760, 690], fill=INK)                                 # lens ring
    cd.ellipse([550, 480, 710, 640], fill=AMBER_BOTTOM)                        # lens glass
    cd.ellipse([585, 505, 640, 560], fill=CREAM)                               # glint
    cd.rounded_rectangle([780, 400, 850, 440], radius=18, fill=AMBER_TOP)      # flash
    cam = cam.rotate(8, resample=Image.BICUBIC, center=(620, 525))
    img.alpha_composite(cam)
    return img


def main() -> None:
    os.makedirs(ASSETS, exist_ok=True)
    big = draw()
    big.resize((256, 256), Image.LANCZOS).save(os.path.join(ASSETS, "logo-256.png"))
    big.resize((180, 180), Image.LANCZOS).save(os.path.join(ASSETS, "apple-touch-icon.png"))
    big.resize((192, 192), Image.LANCZOS).save(os.path.join(ASSETS, "logo-192.png"))     # Android home screen
    big.resize((512, 512), Image.LANCZOS).save(os.path.join(ASSETS, "logo-512.png"))
    big.save(os.path.join(ASSETS, "icon.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("wrote", os.path.abspath(ASSETS))


if __name__ == "__main__":
    main()
