"""Median face box per take (Haar cascade on frames every 0.5 s) -> work/build/faces.json"""
import json, subprocess, sys
import cv2, numpy as np
casc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_alt2.xml")
takes = ["raw/IMG_7610.mp4", "raw/IMG_7611.MOV", "raw/IMG_7613.mp4", "raw/IMG_7614.mp4", "raw/IMG_7615.MOV"]
out = {}
for f in takes:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-vf", "fps=2,scale=960:540", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                         capture_output=True, check=True).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, 540, 960)
    boxes = []
    for g in frames:
        fs = casc.detectMultiScale(cv2.equalizeHist(g), 1.05, 3, minSize=(50, 50))
        if len(fs):
            x, y, w, h = max(fs, key=lambda b: b[2] * b[3]); boxes.append((x, y, w, h))
    b = np.median(np.array(boxes), axis=0) * 2 if boxes else None
    out[f] = {"n": len(frames), "found": len(boxes), "box": [round(float(v)) for v in b] if b is not None else None,
              "spread_x": round(float(np.std([x for x, *_ in boxes]) * 2), 1) if boxes else None}
    print(f, out[f], flush=True)
json.dump(out, open("work/build/faces.json", "w"), indent=1)
