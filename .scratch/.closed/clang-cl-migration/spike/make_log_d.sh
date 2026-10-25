#!/usr/bin/env bash
# Log d: the control run. Same toy, same ccache settings, same two trees — only the compiler is
# cl.exe instead of clang-cl. This is what makes log c's cleanliness meaningful.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
WT="$(cd "$HERE/../../.." && pwd)"
OUT="$WT/.scratch/clang-cl-migration/logs"
mkdir -p "$OUT"
CACHE="$HERE/cache-d"
rm -rf "$CACHE"
B1="$HERE/t1/build-msvc-cl-ccache-cl"
B2="$HERE/t2/build-msvc-cl-ccache-cl"
rm -rf "$B1/obj" "$B1/.ninja_deps" "$B1/.ninja_log" "$B1/toy.exe"
rm -rf "$B2/obj" "$B2/.ninja_deps" "$B2/.ninja_log" "$B2/toy.exe"
mkdir -p "$B1/obj" "$B2/obj"

env1=(CCACHE_DIR="$CACHE" CCACHE_BASEDIR="$HERE/t1" CCACHE_NOHASHDIR=true CCACHE_MAXSIZE=2G)
env2=(CCACHE_DIR="$CACHE" CCACHE_BASEDIR="$HERE/t2" CCACHE_NOHASHDIR=true CCACHE_MAXSIZE=2G)

{
  echo "# Control run: the same toy with cl.exe (VS 18, 14.51.36231), same ccache settings,"
  echo "# same two trees, same deps = msvc rule — only the compiler differs from log c."
  echo "# Note cl's prefix is localized on this machine: 注意: 包含文件:"
  echo
  echo "## step 1: replay t1's edge through ccache, cold cache (a miss: cl speaks)"
  python "$HERE/run.py" ${env1[@]} python "$HERE/replay_edge.py" t1/build-msvc-cl-ccache-cl obj/main.obj
  echo
  echo "## step 2: ninja -C t1"
  python "$HERE/run.py" ${env1[@]} ninja -C "$B1" 2>&1
  echo
  echo "## step 3: replay t2's edge (same cache, CCACHE_BASEDIR=t2) — this is a hit"
  python "$HERE/run.py" ${env2[@]} python "$HERE/replay_edge.py" t2/build-msvc-cl-ccache-cl obj/main.obj
  echo
  echo "## step 4: ninja -C t2"
  python "$HERE/run.py" ${env2[@]} ninja -C "$B2" 2>&1
  echo
  echo "## step 5: ccache -s"
  python "$HERE/run.py" CCACHE_DIR="$CACHE" ccache -s | head -8
  echo
  echo "## step 6: ninja -C t2 -t deps   (the table t2 now carries)"
  python "$HERE/run.py" ninja -C "$B2" -t deps
  echo
  echo "## step 7: does t2's dependency table mention t1?"
  python "$HERE/run.py" ninja -C "$B2" -t deps | grep -i t1
  echo "(grep exit $? — 0 means it found a line of the other tree)"
  echo
  echo "## step 8: is t2 still dirty on the next build?"
  python "$HERE/run.py" ${env2[@]} ninja -C "$B2" 2>&1
  echo "--- second ---"
  python "$HERE/run.py" ${env2[@]} ninja -C "$B2" 2>&1
} > "$OUT/d-cl-control-leak.txt" 2>&1
cat "$OUT/d-cl-control-leak.txt"
