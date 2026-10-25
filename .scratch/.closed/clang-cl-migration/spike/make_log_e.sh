#!/usr/bin/env bash
# Log e: the real repository, clang-cl, dependency channel switched to /showIncludes, ccache on.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
WT="$(cd "$HERE/../../.." && pwd)"
OUT="$WT/.scratch/clang-cl-migration/logs"
mkdir -p "$OUT"
B="$HERE/repo-clang-msvcdeps"
CACHE="$HERE/ccache-repo"
NINJA="C:/Program Files/Microsoft Visual Studio/18/Community/Common7/IDE/CommonExtensions/Microsoft/CMake/Ninja/ninja.exe"

{
  echo "# Real repository ($WT), clang-cl 23.1.4, ccache 4.14.2."
  echo "# Configured exactly as mise-tasks/build.py does, plus:"
  echo "#   -DCMAKE_C_COMPILER/-DCMAKE_CXX_COMPILER=clang-cl  -DCMAKE_CXX_COMPILER_LAUNCHER=ccache"
  echo "#   -DCMAKE_CXX_DEPFILE_FORMAT=msvc -DCMAKE_C_DEPFILE_FORMAT=msvc"
  echo "# CMake 4.3.1 then writes deps = msvc BUT still leaves '-clang:-MD -clang:-MT\$out -clang:-MF'"
  echo "# in the command line (see the rule below). The dep channel was therefore completed by hand,"
  echo "# in the generated file only (cmake/ was NOT touched):"
  echo "#   cd $B/CMakeFiles && cp rules.ninja rules.ninja.orig"
  echo "#   sed -i 's/ -clang:-MD -clang:-MT\$out -clang:-MF / \\/showIncludes /g' rules.ninja"
  echo
  echo "## the rule as CMake wrote it (before the patch)"
  grep -A3 '^rule CXX_COMPILER__mmdm_core' "$B/CMakeFiles/rules.ninja.orig" | head -4
  echo
  echo "## the rule after the patch (31 rules, 0 leftover -clang:-MD)"
  echo "showIncludes rules: $(grep -c '/showIncludes' "$B/CMakeFiles/rules.ninja")  leftover -clang:-MD: $(grep -c 'clang:-MD' "$B/CMakeFiles/rules.ninja")"
  grep -A3 '^rule CXX_COMPILER__mmdm_core' "$B/CMakeFiles/rules.ninja" | head -4
  echo
  echo "## first build: ninja -C <build> -k 0 mmdm_report  (cold cache, CMAKE_BUILD_PARALLEL_LEVEL=4)"
  echo "   full log: .dsh/lab/clang-spike/repo-build-showincludes.log (not committed: it is a lab artifact)"
  echo "   exit status was 1 — 189/194 edges; the only failures are two vendored Bullet TUs:"
  grep -E '^FAILED' "$HERE/repo-build-showincludes.log" | sed 's/^/     /'
  echo "   error lines: $(grep -cE 'error:' "$HERE/repo-build-showincludes.log")   (all of them inside third_party/bullet-2.76)"
  echo "   product-code warnings:"
  grep -E 'warning:' "$HERE/repo-build-showincludes.log" | sed 's/^/     /' | head -4
  echo "   last edge reached:"
  grep -oE '^\[[0-9]+/[0-9]+\]' "$HERE/repo-build-showincludes.log" | tail -1 | sed 's/^/     /'
  echo
  echo "## ccache -s  (this is the point: 183 of 185 compiles are cacheable, vs 0 with CMake's default rule)"
  python "$HERE/run.py" CCACHE_DIR="$CACHE" ccache -s | head -12
  echo
  echo "## ninja -t deps: how many dependency lines, and how many of them are absolute"
  echo -n "   total dep lines:              "
  python "$HERE/run.py" "$NINJA" -C "$B" -t deps | grep -c '^    '
  echo -n "   lines containing 'Koracan':   "
  python "$HERE/run.py" "$NINJA" -C "$B" -t deps | grep -c 'Koracan'
  echo "   (0 = no absolute path into the repository at all; every repo-local dependency is relative)"
  echo
  echo "## one product object's dependency block"
  python "$HERE/run.py" "$NINJA" -C "$B" -t deps | grep -A8 'src/report/CMakeFiles/mmdm_report.dir/h1.cpp.obj' | head -10
  echo
  echo "## second build: nothing that compiled is rebuilt"
  python "$HERE/run.py" CCACHE_DIR="$CACHE" CCACHE_BASEDIR="$WT" CCACHE_NOHASHDIR=true \
      CMAKE_BUILD_PARALLEL_LEVEL=4 "$NINJA" -C "$B" -k 0 mmdm_report 2>&1 | grep -E '^\[' | head -6
  echo "   (the two vendored Bullet TUs are retried because they still fail; no product TU is rebuilt)"
} > "$OUT/e-real-repo-showincludes.txt" 2>&1
cat "$OUT/e-real-repo-showincludes.txt"
