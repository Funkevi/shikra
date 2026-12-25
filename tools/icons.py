"""Draws the icon files of all three apps from shikra/web/icon.svg: python tools/icons.py (needs Chrome and Pillow)"""
import io
import re
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
WEB, ANDROID, IOS = ROOT / "shikra" / "web", ROOT / "phone" / "android" / "app" / "src" / "main" / "res", ROOT / "phone" / "ios" / "Runner" / "Assets.xcassets" / "AppIcon.appiconset"
svg = (WEB / "icon.svg").read_text(encoding="utf-8")
square = svg.replace('rx="14" ', "")  # phones round the corners themselves
bird = re.sub(r"<rect[^>]*/>", "", svg).replace('viewBox="0 0 64 64"', 'viewBox="-18.5 -16 99 99"')  # inside the circle that no phone cuts off
one_colour = re.sub(r'(fill|stroke)="#(?!1766e8|12285c)[0-9a-f]{6}"', r'\1="#ffffff"', bird).replace('stroke="#1766e8"', 'stroke="none"')
with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome", headless=True)

    def draw(size: int, picture: str = svg) -> Image.Image:
        page = browser.new_page(viewport={"width": size, "height": size})
        page.set_content(f"<style>body{{margin:0}}svg{{display:block;width:{size}px;height:{size}px}}</style>{picture}")
        out = Image.open(io.BytesIO(page.screenshot(omit_background=True))).convert("RGBA")
        page.close()
        return out

    sizes = {s: draw(s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256, 512)}
    sizes[512].save(WEB / "icon-512.png", optimize=True)
    small = [sizes[s] for s in sorted(sizes) if s <= 256]
    small[-1].save(WEB / "icon.ico", sizes=[p.size for p in small], append_images=small[:-1])
    if ANDROID.is_dir():
        sizes[256].save(ROOT / "phone" / "assets" / "icon.png", optimize=True)
        for name, times in {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}.items():
            folder = ANDROID / f"mipmap-{name}"
            draw(round(48 * times)).save(folder / "ic_launcher.png", optimize=True)
            draw(round(108 * times), bird).save(folder / "ic_front.png", optimize=True)
            draw(round(108 * times), one_colour).save(folder / "ic_plain.png", optimize=True)
    if IOS.is_dir():
        for file in IOS.glob("Icon-App-*.png"):
            points, times = re.fullmatch(r"Icon-App-([\d.]+)x[\d.]+@(\d)x", file.stem).groups()
            draw(round(float(points) * int(times)), square).convert("RGB").save(file, optimize=True)
    browser.close()
print("drawn")
