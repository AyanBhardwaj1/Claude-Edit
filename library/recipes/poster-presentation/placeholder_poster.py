"""A clearly-labelled stand-in poster (3000x2000) with the sections where the brief places them: used only until the
real SDS321_Poster_hi-res.png arrives."""
import json
from PIL import Image, ImageDraw, ImageFont
W, H = 3000, 2000
im = Image.new("RGB", (W, H), "#ffffff"); d = ImageDraw.Draw(im)
B = "/usr/share/fonts/opentype/inter/Inter-Bold.otf"; M = "/usr/share/fonts/opentype/inter/Inter-Medium.otf"
d.rectangle([0, 0, W, 230], fill="#BF5700")
d.text((60, 50), "How Risky Is One Year in the Stock Market?", font=ImageFont.truetype(B, 110), fill="white")
d.text((60, 250), "POSTER PLACEHOLDER: the final video uses SDS321_Poster_hi-res.png", font=ImageFont.truetype(B, 60), fill="#c0392b")
names = {"intro": "Introduction", "keyresults": "Key results (4 tiles)", "proof24": "Proof of Work: steps 2-4", "fig1": "Figure 1",
         "fig2": "Figure 2", "fig3": "Figure 3", "fig4": "Figure 4", "proof5": "Proof of Work: step 5", "conclusion": "Conclusion"}
for k, v in json.load(open("work/build/sections.json")).items():
    if k.startswith("_"): continue
    x, y, w, h = v
    r = [x * W, y * H, (x + w) * W, (y + h) * H]
    d.rounded_rectangle(r, 24, fill="#f4f6f8", outline="#9aa5b1", width=6)
    d.text((r[0] + 30, r[1] + 24), names[k], font=ImageFont.truetype(B, 56), fill="#33414e")
    for i in range(3):
        d.rounded_rectangle([r[0] + 30, r[1] + 120 + i * 60, r[2] - 30 - i * 80, r[1] + 150 + i * 60], 10, fill="#d9dee4")
im.save("work/build/poster_placeholder.png")
print("ok")
