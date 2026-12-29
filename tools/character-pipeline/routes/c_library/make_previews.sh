#!/usr/bin/env bash
# Re-render previews/route_c: make_previews.sh WORKDIR SWORD.glb   (WORKDIR as used by build_all.sh; about 15 minutes on an idle machine)
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"; work="$1"; sword="$2"; out="$here/../../previews/route_c"; py="${PY:-/opt/venvs/asset-pipeline/bin/python}"
export TMPDIR="$work/tmp"; mkdir -p "$TMPDIR" "$out"; o="$work/out"
p() { nice -n 5 "$py" -I "$here/preview.py" "$@" 2>&1 | grep -E 'Traceback|Error' | grep -viE 'draco|meshopt'; }
sheets() { # name glb sword room
  for c in idle walk run jump_start fall land attack_1 attack_2; do p sheet "$2" "$TMPDIR/$1_$c.jpg" --clip $c --n 7 --w 200 --h 230 --room "$4" --sword "$3"; done
  convert "$TMPDIR/$1_"{idle,walk,run,fall}.jpg -append -quality 82 "$out/$1_clips_loops.jpg"
  convert "$TMPDIR/$1_"{jump_start,land,attack_1,attack_2}.jpg -append -quality 82 "$out/$1_clips_oneshots.jpg"
}
k="$o/warrior_kaykit.glb"; ks="$o/sword_kaykit.glb"; q="$o/warrior_quaternius.glb"
want="${3:-all}"
if [ $want = all ] || [ $want = q ]; then
p turn "$q" "$out/quaternius_turnaround_idle.jpg" --clip idle --sword "$sword"
p turn "$q" "$out/quaternius_turnaround_rest.jpg"
p game "$q" "$out/quaternius_game_camera.jpg" --clip run --t 0.23 --sword "$sword"
p closeup "$q" "$out/quaternius_joints.jpg" --sword "$sword" --shots "idle:0:DEF-head:20:0.5,idle:0:DEF-hand.R:-60:0.5,attack_1:0.2:DEF-upper_arm.R:-40:1.0,attack_1:0.3:DEF-hips:60:1.5,run:0.23:DEF-shin.L:70:0.9,run:0.23:DEF-upper_arm.R:200:0.9,land:0.2:DEF-hips:90:1.4,attack_2:0.2:DEF-spine.003:30:1.2"
sheets quaternius "$q" "$sword" 1.45
fi
if [ $want = all ] || [ $want = k ]; then
p turn "$k" "$out/kaykit_turnaround_idle.jpg" --clip idle --sword "$ks"
p turn "$k" "$out/kaykit_turnaround_rest.jpg"
p game "$k" "$out/kaykit_game_camera.jpg" --clip run --t 0.2 --sword "$ks"
p closeup "$k" "$out/kaykit_joints.jpg" --sword "$ks" --shots "attack_1:0.15:upperarm.r:-30:1.1,attack_1:0.45:hand.r:-60:0.9,attack_2:0.4:upperarm.r:-40:1.3,run:0.2:upperleg.l:80:0.7"
sheets kaykit "$k" "$ks" 1.6
fi
if [ $want = all ] || [ $want = x ]; then
p scale "$out/scale_vs_1.8m_box.jpg" "$k:kaykit:-0.95" "$q:quaternius:0.95"
p turn "$o/warrior_kaykit_crimson.glb" "$TMPDIR/kc.jpg" --clip idle --sword "$ks"
convert "$out/kaykit_turnaround_idle.jpg" "$TMPDIR/kc.jpg" -append -resize 1200x -quality 85 "$out/kaykit_recolour_before_after.jpg"
fi
