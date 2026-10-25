#!/usr/bin/env bash
# Log a: what CMake 4.3.1 writes into the ninja rule for clang-cl.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
WT="$(cd "$HERE/../../.." && pwd)"
OUT="$WT/.scratch/clang-cl-migration/logs"
mkdir -p "$OUT"
CC="C:/Users/korac/AppData/Local/mise/installs/clang/23.1.4/Library/bin/clang-cl.exe"
CCA="C:/Users/korac/AppData/Local/mise/shims/ccache.exe"
CMAKE="C:/Program Files/Microsoft Visual Studio/18/Community/Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe"
B="$HERE/t1/build"

{
  echo "# Machine-generated: what CMake 4.3.1 writes into the ninja rule for clang-cl."
  echo "# Reproduce: python spike/populate.py t1 && bash spike/make_log_a.sh"
  echo "#   (configure: cmake -S t1 -B t1/build -G Ninja -DCMAKE_BUILD_TYPE=Release"
  echo "#               -DCMAKE_CXX_COMPILER=<mise clang>/Library/bin/clang-cl.exe"
  echo "#               -DCMAKE_CXX_COMPILER_LAUNCHER=<mise shims>/ccache.exe)"
  echo
  echo "## configure"
  python "$HERE/run.py" "$CMAKE" -S "$HERE/t1" -B "$B" -G Ninja -DCMAKE_BUILD_TYPE=Release \
      "-DCMAKE_CXX_COMPILER=$CC" "-DCMAKE_CXX_COMPILER_LAUNCHER=$CCA" 2>&1 | tail -5
  echo
  echo "## grep -A6 '^rule CXX_COMPILER' \$B/CMakeFiles/rules.ninja"
  grep -A6 '^rule CXX_COMPILER__toy' "$B/CMakeFiles/rules.ninja"
  echo
  echo "## grep -n 'deps = ' \$B/CMakeFiles/rules.ninja \$B/build.ninja"
  grep -n 'deps = ' "$B/CMakeFiles/rules.ninja" "$B/build.ninja"
  echo
  echo "## compiler identification"
  python "$HERE/run.py" "$CMAKE" -S "$HERE/t1" -B "$B" 2>&1 | grep -E 'compiler identification' || \
      grep -E 'The CXX compiler identification' "$B/CMakeFiles/CMakeConfigureLog.yaml" 2>/dev/null | head -1
} > "$OUT/a-cmake-rule-clang-cl.txt" 2>&1
cat "$OUT/a-cmake-rule-clang-cl.txt"
