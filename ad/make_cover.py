"""릴스/쇼츠 커버 이미지 (1080x1920).
프로필 격자에는 가운데 3:4(1080x1440, y=240~1680)만 보이므로 핵심 글자·캐릭터를 안전 영역에 배치.

사용: python ad/make_cover.py -> ad/cover.jpg (+ ad/cover_grid_preview.jpg)
"""
import os
import runpy

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
A = runpy.run_path(os.path.join(HERE, "make_ad.py"), run_name="cover")
W, H, INK, GOLD, CORAL, ACCENT = A["W"], A["H"], A["INK"], A["GOLD"], A["CORAL"], A["ACCENT"]
font, paste, sprite, bubble, badge = A["font"], A["paste"], A["sprite"], A["bubble"], A["badge"]
TRIO, CROWN = A["TRIO"], A["CROWN"]

img = A["make_desktop"]()
d = ImageDraw.Draw(img)

# 상단 업그레이드 배지 (격자 안전 영역 y >= 260)
badge(img, "★ 2026 NEW · 바탕화면 포스트잇 + AI 비서", 268, size=34)

# 메인 타이틀
f1 = font(138)
for i, line in enumerate(["바탕화면에", "AI 비서가 산다!"]):
    tw = f1.getlength(line)
    d.text(((W - tw) / 2, 360 + i * 168), line, font=f1, fill=(255, 255, 255, 255),
           stroke_width=14, stroke_fill=INK + (255,))

f2 = font(48)
sub = "포스트잇 4분할 · 한글 OCR · 뽀모도로 · 8그룹"
d.text(((W - f2.getlength(sub)) / 2, 715), sub, font=f2, fill=GOLD + (255,))

# CTA 알약 스티커
t = "★ 무료 체험 30회 · 댓글에 '링크'!"
f3 = font(42)
sw_ = int(f3.getlength(t)) + 92
sticker = Image.new("RGBA", (sw_, 116), (0, 0, 0, 0))
sd = ImageDraw.Draw(sticker)
sd.rounded_rectangle([0, 0, sw_ - 1, 115], radius=58, fill=CORAL + (255,), outline=GOLD + (255,), width=4)
sd.text(((sw_ - f3.getlength(t)) / 2, 27), t, font=f3, fill=(255, 255, 255, 255))
sticker = sticker.rotate(-1.8, resample=Image.BICUBIC, expand=True)
img.alpha_composite(sticker, ((W - sticker.width) // 2, 805))

# 뒤쪽 미니 포스트잇 장식
A["sticky_card"](img, (80, 960, 480, 1150), "■ 오늘 할 일 (3)", (255, 246, 194), (255, 223, 107), (201, 151, 0))
A["sticky_card"](img, (600, 960, 1000, 1150), "■ 메모 · 4분할", (220, 248, 228), (156, 226, 178), (30, 142, 72))

# 오리지널 캐릭터 3인방 + 왕관 + 말풍선
specs = [
    (TRIO[0], 235, 275, "비서 도착!"),
    (TRIO[1], 540, 295, "할 일 찰칵!"),
    (TRIO[2], 845, 275, "OCR 복사!"),
]
for i, (name, cx, h, say) in enumerate(specs):
    im = sprite(name, "happy" if i == 1 else "idle", h)
    paste(img, im, cx, A["FLOOR"])
    if i == 0:
        paste(img, CROWN, cx, A["FLOOR"] - im.height + 16)
    bubble(img, cx, A["FLOOR"] - im.height - 18, say, 40)

out = img.convert("RGB")
out.save(os.path.join(HERE, "cover.jpg"), quality=92)
grid = out.crop((0, 240, W, 240 + 1440)).resize((540, 720), Image.LANCZOS)
grid.save(os.path.join(HERE, "cover_grid_preview.jpg"), quality=90)
print("cover ->", os.path.join(HERE, "cover.jpg"))
