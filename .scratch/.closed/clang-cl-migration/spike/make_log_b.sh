#!/usr/bin/env bash
# Log b: ccache 4.14.2 against CMake's default clang-cl rule (deps = gcc, /clang:-MD).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
WT="$(cd "$HERE/../../.." && pwd)"
OUT="$WT/.scratch/clang-cl-migration/logs"
mkdir -p "$OUT"
rm -rf "$HERE/ccache-cmake" "$HERE/ccache-debug"
mkdir -p "$HERE/ccache-debug"

ENV_ARGS=(CCACHE_DIR="$HERE/ccache-cmake" CCACHE_BASEDIR="$HERE/t1" CCACHE_NOHASHDIR=true CCACHE_MAXSIZE=2G)

{
  echo "# ccache 4.14.2 against CMake's default clang-cl rule (deps = gcc, /clang:-MD)."
  echo "# Reproduce: run.py <ENV_ARGS> CCACHE_DEBUG=1 CCACHE_LOGFILE=<log> cmake --build t1/build"
  echo "# t1 is configured exactly as in a-cmake-rule-clang-cl.txt (cold cache here)."
  echo
  echo "## cmake --build t1/build   (cold cache, CCACHE_DEBUG=1)"
  python "$HERE/run.py" ${ENV_ARGS[@]} CCACHE_DEBUG=1 CCACHE_DEBUGDIR="$HERE/ccache-debug" \
      CCACHE_LOGFILE="$HERE/ccache-debug/ccache.log" cmake --build "$HERE/t1/build" 2>&1 | sed 's/^/    /'
  echo
  echo "## ccache debug log: what it says about the /clang: options"
  grep -E 'Compiler option|Result:|Compiler type:' "$HERE/ccache-debug/ccache.log" | sed -E 's/^\[[^]]*\] //' | head -12
  echo
  echo "## ccache -s"
  python "$HERE/run.py" CCACHE_DIR="$HERE/ccache-cmake" ccache -s | head -12
  echo
  echo "## does CCACHE_IGNORE_OPTIONS rescue it? (rebuild, those options ignored)"
  touch "$HERE/t1/src/main.cpp"
  python "$HERE/run.py" ${ENV_ARGS[@]} "CCACHE_IGNORE_OPTIONS=-clang:-MD,-clang:-MT*,-clang:-MF*" \
      cmake --build "$HERE/t1/build" 2>&1 | sed 's/^/    /'
  python "$HERE/run.py" CCACHE_DIR="$HERE/ccache-cmake" ccache -s | head -4
} > "$OUT/b-ccache-refuses-clang-md.txt" 2>&1
cat "$OUT/b-ccache-refuses-clang-md.txt"
