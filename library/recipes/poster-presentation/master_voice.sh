#!/bin/bash
# voice_raw.wav -> voice.wav: light clean-up and 2-pass loudnorm to -16 LUFS (as the brief asks)
set -e
cd "$(dirname "$0")"
CH="highpass=f=80,afftdn=nr=8:nf=-45,deesser=i=0.25:m=0.5:f=0.5,acompressor=threshold=-20dB:ratio=2.5:attack=8:release=120:makeup=2"
J=$(ffmpeg -hide_banner -nostats -i voice_raw.wav -af "$CH,loudnorm=I=-16:TP=-1.5:LRA=9:print_format=json" -f null - 2>&1 | sed -n '/^{/,/^}/p')
g() { echo "$J" | python3 -c "import json,sys;print(json.load(sys.stdin)['$1'])"; }
ffmpeg -v error -y -i voice_raw.wav -af "$CH,loudnorm=I=-16:TP=-1.5:LRA=9:measured_I=$(g input_i):measured_TP=$(g input_tp):measured_LRA=$(g input_lra):measured_thresh=$(g input_thresh):offset=$(g target_offset):linear=true,aresample=48000" -ac 2 -c:a pcm_s24le voice.wav
ffmpeg -hide_banner -nostats -i voice.wav -af ebur128 -f null - 2>&1 | grep -E "^\s+I:" | tail -1
