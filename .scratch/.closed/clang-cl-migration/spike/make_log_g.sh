#!/usr/bin/env bash
# Log g: clang-cl without vcvars — what it still needs, and link.exe vs lld.
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
WT="$(cd "$HERE/../../.." && pwd)"
OUT="$WT/.scratch/clang-cl-migration/logs"
mkdir -p "$OUT"

{
  echo "# clang-cl 23.1.4 without vcvars64.bat."
  echo "# (a) only INCLUDE/LIB, built from vswhere output; (b) no INCLUDE/LIB at all, flags only."
  echo
  echo "## (a) INCLUDE/LIB only"
  python "$HERE/run.py" python "$HERE/novcvars.py" include-lib
  echo
  echo "## (b) no INCLUDE, no LIB: --target + -imsvc + /link /libpath, link.exe from PATH"
  python "$HERE/run.py" python "$HERE/novcvars.py" flags-only
  echo
  echo "## is there an lld-link in the mise clang package?"
  echo -n "    entries matching lld/link in the clang bin dir: "
  ls "$(dirname "$(command -v clang-cl 2>/dev/null || echo /nonexistent)")" 2>/dev/null | grep -ci lld || true
  python "$HERE/run.py" python - <<'PY'
import os
BIN = r"C:\Users\korac\AppData\Local\mise\installs\clang\23.1.4\Library\bin"
print("    " + BIN + " -> " + repr(sorted(n for n in os.listdir(BIN)
                                         if "lld" in n.lower() or n.lower().startswith("link"))))
PY
  echo
  echo "## what a CMake clang-cl link rule actually calls (from log e's build directory)"
  grep -A3 '^rule CXX_EXECUTABLE_LINKER__mmdm_' "$HERE/repo-clang-msvcdeps/CMakeFiles/rules.ninja" | head -3 \
      | sed -E 's/(cmake\.exe) .*-- /\1 ... -E vs_link_exe ... -- /'
} > "$OUT/g-clang-cl-without-vcvars.txt" 2>&1
cat "$OUT/g-clang-cl-without-vcvars.txt"
