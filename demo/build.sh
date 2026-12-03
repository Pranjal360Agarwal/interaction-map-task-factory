#!/usr/bin/env bash
# Build the walkthrough video: demo/out/taskfactory-demo.mp4
#   demo/build.sh            record all scenes, narrate, assemble
#   SKIP_RECORD=1 demo/build.sh   reuse existing scene recordings
# Needs: vhs (brew install vhs -> ffmpeg, ttyd), macOS `say`, the venv at ~/.venvs/tf.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=demo/out
VOICE="${VOICE:-Samantha}"
mkdir -p "$OUT"

dur() { ffprobe -v error -show_entries format=duration -of csv=p=0 "$1"; }

scenes=$(ls demo/scenes/[0-9]*.tape | sort)
for tape in $scenes; do
  name=$(basename "$tape" .tape)
  if [[ "${SKIP_RECORD:-0}" != "1" || ! -f "$OUT/$name.mp4" ]]; then
    echo "recording $name"
    vhs "$tape" >/dev/null
  fi
  say -v "$VOICE" -r 172 -o "$OUT/$name.aiff" -f "demo/narration/$name.txt"
done

list="$OUT/concat.txt"; : > "$list"
for tape in $scenes; do
  name=$(basename "$tape" .tape)
  v=$(dur "$OUT/$name.mp4"); a=$(dur "$OUT/$name.aiff")
  target=$(python3 -c "print(round($a + 1.5, 2))")
  read -r mode factor <<<"$(python3 -c "
v,t=$v,$target
print(('speed', round(v/t,3)) if v>t*1.15 else ('pad', round(max(t-v,0)+0.05,2)))" | tr -d "(),'")"
  if [[ "$mode" == "speed" ]]; then
    vf="setpts=PTS/$factor"
  else
    vf="tpad=stop_mode=clone:stop_duration=$factor"
  fi
  echo "assembling $name (video ${v}s, narration ${a}s, $mode $factor)"
  ffmpeg -v error -y -i "$OUT/$name.mp4" -i "$OUT/$name.aiff" \
    -filter_complex "[0:v]$vf,fps=30,format=yuv420p[v];[1:a]adelay=400|400,apad[a]" \
    -map "[v]" -map "[a]" -t "$target" -c:v libx264 -preset medium -crf 20 \
    -c:a aac -b:a 160k -ar 48000 -ac 2 "$OUT/$name.final.mp4"
  echo "file '$name.final.mp4'" >> "$list"
done

ffmpeg -v error -y -f concat -safe 0 -i "$list" -c copy "$OUT/taskfactory-demo.mp4"
echo "wrote $OUT/taskfactory-demo.mp4 ($(dur "$OUT/taskfactory-demo.mp4")s)"
