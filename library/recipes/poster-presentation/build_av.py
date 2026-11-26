"""Speech track: the 5 takes trimmed (one in-take pause cut), 6-frame cross-dissolves, webcam cropped 3:4 on the face
-> work/build/face.mp4 (300x400 30 fps) + voice_raw.wav, and timeline.json (output time of every word)."""
import json, subprocess
FPS, XF = 30, 0.2                      # 6-frame dissolve
takes = ["raw/IMG_7610.mp4", "raw/IMG_7611.MOV", "raw/IMG_7613.mp4", "raw/IMG_7614.mp4", "raw/IMG_7615.MOV"]
edl = json.load(open("work/edl.json"))
faces = json.load(open("work/build/faces.json"))
words = json.load(open("work/transcript.json"))["words"]
segs = {k: [] for k in range(5)}
for s in edl["segments"]:
    segs[s["src"]].append([s["start"], s["end"]])
segs[0][0][0] = 0.15                                   # a breath before "Hi"
segs[4] = [[segs[4][0][0], 13.86], [14.12, 15.10]]     # the 0.5 s pause before "Thanks for watching" (audio: 13.75-14.24)
crops = []
for k, f in enumerate(takes):
    x, y, w, h = faces[f]["box"]; cx, cy = x + w / 2, y + h / 2
    CW, CH = 720, 960
    left = int(min(max(cx - CW / 2, 0), 1920 - CW)); top = int(min(max(cy - 0.38 * CH, 0), 1080 - CH))
    crops.append((left, top))
# filter graph: per take, trim its segments and concat; then xfade the takes
fc, lens = [], []
for k in range(5):
    parts = []
    for j, (a, b) in enumerate(segs[k]):
        l, t = crops[k]
        fc.append(f"[{k}:v:0]trim={a:.3f}:{b:.3f},setpts=PTS-STARTPTS,fps={FPS},crop=720:960:{l}:{t},scale=300:400:flags=lanczos,setsar=1,format=yuv420p[v{k}_{j}]")
        fc.append(f"[{k}:a:0]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=mono,"
                  f"afade=t=in:d=0.01,afade=t=out:st={b - a - 0.01:.3f}:d=0.01[a{k}_{j}]")
        parts.append(j)
    if len(parts) > 1:
        fc.append("".join(f"[v{k}_{j}][a{k}_{j}]" for j in parts) + f"concat=n={len(parts)}:v=1:a=1[v{k}c][a{k}]")
        fc.append(f"[v{k}c]settb=1/{FPS},fps={FPS}[v{k}]")        # concat leaves a microsecond timebase: xfade needs 1/30
    else:
        fc.append(f"[v{k}_0]null[v{k}]"); fc.append(f"[a{k}_0]anull[a{k}]")
    lens.append(sum(b - a for a, b in segs[k]))
# Pauses to bring the video to about 1:50 without touching the speech: an intro hold, a pause after each take (the music
# comes up, the poster moves to the next section) and an outro. The webcam stays live: a ping-pong of the silent
# second after the take, at normal speed.
INTRO, GAP, OUTRO = 2.25, 2.75, 3.0
tails = {0: (22.40, 23.10), 1: (16.37, 16.78), 2: (20.27, 20.94), 3: (22.43, 22.84), 4: (15.10, 15.77)}
extra = []                                             # each pause reads its own copy of the tail (one shared input deadlocks)
def hold(name, k, length):
    a, b = tails[k]; l, t = crops[k]
    n = int(length / (2 * (b - a))) + 2
    extra.append(["-ss", f"{a:.3f}", "-t", f"{b - a:.3f}", "-i", takes[k]])
    idx = 5 + len(extra) - 1
    fc.append(f"[{idx}:v:0]setpts=PTS-STARTPTS,fps={FPS},crop=720:960:{l}:{t},scale=300:400:flags=lanczos,"
              f"setsar=1,format=yuv420p,split[{name}f][{name}r0];[{name}r0]reverse[{name}r];"
              f"[{name}f][{name}r]concat=n=2:v=1:a=0,loop=loop={n}:size={int((b - a) * 2 * FPS) + 2}:start=0,"
              f"trim=duration={length:.3f},setpts=PTS-STARTPTS,settb=1/{FPS},fps={FPS}[v{name}]")
    fc.append(f"anullsrc=r=48000:cl=mono,atrim=duration={length:.3f}[a{name}]")
    return f"v{name}", f"a{name}"
order = [hold("intro", 0, INTRO)]
for k in range(5):
    order.append((f"v{k}", f"a{k}"))
    order.append(hold(f"gap{k}", k, GAP if k < 4 else OUTRO))
clip_len = [INTRO] + [x for k in range(5) for x in (lens[k], GAP if k < 4 else OUTRO)]
prev_v, prev_a = order[0]; t = clip_len[0]
clip_start = [0.0]
for i in range(1, len(order)):
    off = t - XF
    v, au = order[i]
    fc.append(f"[{prev_v}][{v}]xfade=transition=fade:duration={XF}:offset={off:.3f}[x{i}]")
    fc.append(f"[{prev_a}][{au}]acrossfade=d={XF}:c1=tri:c2=tri[y{i}]")
    clip_start.append(off); prev_v, prev_a = f"x{i}", f"y{i}"; t = off + clip_len[i]
starts = [clip_start[1 + 2 * k] for k in range(5)]
gaps = [clip_start[2 + 2 * k] for k in range(5)]
cmd = ["ffmpeg", "-v", "error", "-y"]
for f in takes: cmd += ["-i", f]
for e in extra: cmd += e
cmd += ["-filter_complex", ";".join(fc), "-map", f"[{prev_v}]", "-c:v", "libx264", "-crf", "14", "-preset", "medium", "-r", str(FPS),
        "work/build/face.mp4", "-map", f"[{prev_a}]", "-c:a", "pcm_s24le", "work/build/voice_raw.wav"]
subprocess.run(cmd, check=True)
# where each word lands in the output
out = []
for w in words:
    k = w["src"]; acc = 0.0
    for a, b in segs[k]:
        mid = (w["start"] + w["end"]) / 2
        if a <= mid <= b:
            o = starts[k] + acc
            out.append({"id": w.get("id"), "take": k, "text": w["text"], "start": round(o + max(w["start"], a) - a, 3), "end": round(o + min(w["end"], b) - a, 3)})
            break
        acc += b - a
json.dump({"duration": round(t, 3), "takes": [{"start": round(s, 3), "len": round(l, 3), "pause_after": round(g, 3)} for s, l, g in zip(starts, lens, gaps)],
           "crops": crops, "words": out}, open("work/build/timeline.json", "w"), indent=1)
print("duration", round(t, 2), "takes", [round(s, 2) for s in starts], "words", len(out), "of", len(words))
