#!/usr/bin/env bash
# Log f: what vcvars actually costs, cold vs hot (the machine cache is moved, not deleted).
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
WT="$(cd "$HERE/../../.." && pwd)"
OUT="$WT/.scratch/clang-cl-migration/logs"
mkdir -p "$OUT"
CACHE="$HERE/vcmachine"
rm -rf "$CACHE"

{
  echo "# What the vcvars capture costs (tools/cmake_driver.py)."
  echo "# Cache location: <MMDM_MACHINE_CACHE or %LOCALAPPDATA%\mikumikudream>/toolchain-env/vcvars-<digest>.json"
  echo "# Key: vcvars path + mtime + size (ENV_CACHE_VERSION=1). Moved here with MMDM_MACHINE_CACHE,"
  echo "# so the real machine cache was not touched. One measurement per process."
  echo
  echo "## cold: cache file unlinked before each run"
  for i in 1 2 3; do python "$HERE/run.py" python "$HERE/vcvars_cost.py" "$CACHE" cold; done
  echo
  echo "## hot: the same cache file present"
  for i in 1 2 3; do python "$HERE/run.py" python "$HERE/vcvars_cost.py" "$CACHE" hot; done
  echo
  echo "## where the capture lives and what it is keyed on"
  sed -n '86,110p' "$WT/tools/cmake_driver.py"
} > "$OUT/f-vcvars-cost.txt" 2>&1
cat "$OUT/f-vcvars-cost.txt"
