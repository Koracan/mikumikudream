#!/usr/bin/env bash
# Tech lead's acceptance run for .scratch/physics-collapse (ticket 04). Run from the repository root.
# Expected values come from the asset (tools/pmx_limits.py / inspect), never from the implementation.
set -u
OUT=build/recon/final
mkdir -p "$OUT"
EXE=build/mmdm.exe
GUI=build/mmdm_gui.exe
PRE_FIX=.dsh/wt/physics-judge/build/mmdm.exe   # that worktree's product code is still the pre-fix one
export PATH="/d/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64/bin:$PATH"
export QT_QPA_PLATFORM=offscreen

echo "== A. frame-free separation (no joint frames involved), real asset + lamb, 0..120 =="
"$EXE" bake --model .dsh/tda/miku.pmx --motion .dsh/lamb/lamb-long.vmd --output-dir "$OUT/bake" \
  --start 0 --end 120 --physics on --profile stable --substeps 2 --ground-truth "$OUT/gt.jsonl" 2>&1 | tail -1
node build/recon/separation_all.js build/recon/inspect-miku.json "$OUT/gt.jsonl" "after the fix:" | tail -2
node build/recon/separation_all.js build/recon/inspect-miku.json build/recon/gt-on.jsonl "BEFORE the fix:" | tail -2

echo "== B. the user frame (1339): the tail comes back and the skeleton stops spanning 230 units =="
"$GUI" --window-probe --window-op open-model:.dsh/tda/miku.pmx \
  --window-op open-motion:.dsh/lamb/lamb-long.vmd --window-op frame:1339 \
  --window-op dump-bones:"$OUT/bones-1339.jsonl" 2>&1 | grep -E "^\[TIMELINE-LIVE" | tail -1

echo "== C. the promises that must not move (bit-exact) =="
"$EXE" physics_probe --model .dsh/tda/miku.pmx --frames 240 --bones 0 --output "$OUT/pp240.json" 2>&1 | tail -1
sha256sum "$OUT/pp240.json"   # expected 06cb9135bc0a795f164e9cd48978f83f50fe492ce52dae8d1f175ec417ce7cf4

echo "== D. the judgement: red on the pre-fix binary, green on the fixed one =="
# TRAP: test_65 derives its CLI exe from the GUI path, so --mmdm alone never reaches it.
#       Always set MMDM_GUI_EXE as well, or the green you read is the wrong binary.
export MMDM_GUI_EXE="$PWD/build/mmdm_gui.exe"

PRE="$PRE_FIX" ; [ -f "$PRE" ] || PRE=""
echo "(run: cd .dsh/wt/physics-judge && python tests/run_all.py --pattern 'test_72*.py' --mmdm <exe>)"
