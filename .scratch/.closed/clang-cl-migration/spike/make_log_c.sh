#!/usr/bin/env bash
# Log c: /showIncludes channel, clang-cl, two trees, cross-tree ccache hit.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
WT="$(cd "$HERE/../../.." && pwd)"
OUT="$WT/.scratch/clang-cl-migration/logs"
mkdir -p "$OUT"
CACHE="$HERE/cache-c"
rm -rf "$CACHE"
B1="$HERE/t1/build-msvc-ccache-clang-cl"
B2="$HERE/t2/build-msvc-ccache-clang-cl"
rm -rf "$B1/obj" "$B1/.ninja_deps" "$B1/.ninja_log" "$B1/toy.exe"
rm -rf "$B2/obj" "$B2/.ninja_deps" "$B2/.ninja_log" "$B2/toy.exe"
mkdir -p "$B1/obj" "$B2/obj"

env1=(CCACHE_DIR="$CACHE" CCACHE_BASEDIR="$HERE/t1" CCACHE_NOHASHDIR=true CCACHE_MAXSIZE=2G)
env2=(CCACHE_DIR="$CACHE" CCACHE_BASEDIR="$HERE/t2" CCACHE_NOHASHDIR=true CCACHE_MAXSIZE=2G)

{
  echo "# /showIncludes channel, clang-cl 23.1.4, ccache 4.14.2, two trees with identical layout"
  echo "#   t1 = $HERE/t1      t2 = $HERE/t2"
  echo "# Each build dir has its own CCACHE_BASEDIR; NO launcher shim (no tools/ccache_deps.py)."
  echo "# Rule (gen_ninja.py): clang-cl ... -MD /showIncludes /I<tree>\\third_party /Fo<out> -c <tree>\\src\\main.cpp"
  echo "#                      deps = msvc   +   msvc_deps_prefix = Note: including file:"
  echo
  echo "## step 1: replay t1's edge through ccache while the cache is cold (a miss: the compiler speaks)"
  python "$HERE/run.py" ${env1[@]} python "$HERE/replay_edge.py" t1/build-msvc-ccache-clang-cl obj/main.obj
  echo
  echo "## step 2: ninja -C t1 (rebuilds the edge; the cache is warm now)"
  python "$HERE/run.py" ${env1[@]} ninja -C "$B1" 2>&1
  echo
  echo "## step 3: replay t2's edge through the same cache (its CCACHE_BASEDIR is t2)"
  python "$HERE/run.py" ${env2[@]} python "$HERE/replay_edge.py" t2/build-msvc-ccache-clang-cl obj/main.obj
  echo
  echo "## step 4: ninja -C t2"
  python "$HERE/run.py" ${env2[@]} ninja -C "$B2" 2>&1
  echo
  echo "## step 5: ccache -s  (one miss from t1, one direct hit from t2)"
  python "$HERE/run.py" CCACHE_DIR="$CACHE" ccache -s | head -12
  echo
  echo "## step 6: ninja -C t2 -t deps"
  python "$HERE/run.py" ninja -C "$B2" -t deps
  echo
  echo "## step 7: does t2's dependency table mention t1 at all?"
  python "$HERE/run.py" ninja -C "$B2" -t deps | grep -i t1
  echo "(grep exit $? — 1 means no match)"
  echo
  echo "## step 8: two builds in a row in t2"
  python "$HERE/run.py" ${env2[@]} ninja -C "$B2" 2>&1
  echo "--- second ---"
  python "$HERE/run.py" ${env2[@]} ninja -C "$B2" 2>&1
} > "$OUT/c-showincludes-cross-tree.txt" 2>&1
cat "$OUT/c-showincludes-cross-tree.txt"
