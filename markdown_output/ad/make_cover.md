# make_cover.py

## 파일 정보
- 파일명: make_cover.py
- 언어: Python
- 원본 파일: ad/make_cover.py

## 소스 코드

````python
"""릴스 커버 이미지 (1080x1920). 프로필 격자에는 가운데 3:4(1080x1440)만 보이므로
중요한 글자·캐릭터는 그 안(위아래 240px 안쪽)에 둠.

사용: python ad/make_cover.py -> ad/cover.jpg (+ ad/cover_grid_preview.jpg: 격자에서 보이는 모습)
"""
import os
import runpy

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
A = runpy.run_path(os.path.join(HERE, "make_ad.py"), run_name="cover")
W, H, INK = A["W"], A["H"], A["INK"]
font, paste, sprite, bubble, caption = A["font"], A["paste"], A["sprite"], A["bubble"], A["caption"]

img = A["make_desktop"]()
d = ImageDraw.Draw(img)
# 제목 (격자에서도 보이는 높이: 240~1680)
f1 = font(150)
for i, line in enumerate(["바탕화면에", "친구가 산다!"]):
    tw = f1.getlength(line)
    d.text(((W - tw) / 2, 330 + i * 185), line, font=f1, fill=(255, 255, 255, 255), stroke_width=15,
           stroke_fill=INK + (255,))
f2 = font(62)
sub = "귀여움 + 생산성 · 무료 PC 프로그램"
d.text(((W - f2.getlength(sub)) / 2, 712), sub, font=f2, fill=(80, 64, 120, 255))
# 캐릭터 셋 + 말풍선
for name, cx, h, say in (("치이카와", 260, 300, "흐엥…"), ("하치와레", 540, 330, "안녕~!"), ("우사기", 820, 300, "우라!")):
    paste(img, sprite(name, "happy" if name == "하치와레" else "idle", h), cx, A["FLOOR"])
    bubble(img, cx, A["FLOOR"] - h - 10, say, 46)
# '댓글 링크' 스티커 (격자 안쪽)
t = "댓글에 '링크' → DM으로 보내드려요"
f3 = font(44)
sw_ = int(f3.getlength(t)) + 96                  # 글자 길이에 맞춘 알약
sticker = Image.new("RGBA", (sw_, 120), (0, 0, 0, 0))
sd = ImageDraw.Draw(sticker)
sd.rounded_rectangle([0, 0, sw_ - 1, 119], radius=60, fill=(224, 83, 63, 255))
sd.text(((sw_ - f3.getlength(t)) / 2, 28), t, font=f3, fill=(255, 255, 255, 255))
sticker = sticker.rotate(-2, resample=Image.BICUBIC, expand=True)
img.alpha_composite(sticker, ((W - sticker.width) // 2, 805))

out = img.convert("RGB")
out.save(os.path.join(HERE, "cover.jpg"), quality=92)
grid = out.crop((0, 240, W, 240 + 1440)).resize((540, 720), Image.LANCZOS)
grid.save(os.path.join(HERE, "cover_grid_preview.jpg"), quality=90)
print("cover ->", os.path.join(HERE, "cover.jpg"))
````
