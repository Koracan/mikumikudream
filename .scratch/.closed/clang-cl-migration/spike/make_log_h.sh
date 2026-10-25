#!/usr/bin/env bash
# Log h: does clang-cl work against the MSVC-built Qt binaries (the go/no-go gate)?
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
WT="$(cd "$HERE/../../.." && pwd)"
OUT="$WT/.scratch/clang-cl-migration/logs"
mkdir -p "$OUT"
QT="D:/Koracan/source/cpp/mikumikudream/.dsh/qt/6.11.2/msvc2022_64"
CC="C:/Users/korac/AppData/Local/mise/installs/clang/23.1.4/Library/bin/clang-cl.exe"
CMAKE="C:/Program Files/Microsoft Visual Studio/18/Community/Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe"
NINJA="C:/Program Files/Microsoft Visual Studio/18/Community/Common7/IDE/CommonExtensions/Microsoft/CMake/Ninja/ninja.exe"
SRC="$HERE/qt-toy"
rm -rf "$SRC"
mkdir -p "$SRC"

cat > "$SRC/CMakeLists.txt" <<'CMAKE_EOF'
cmake_minimum_required(VERSION 3.20)
project(qttoy CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
find_package(Qt6 REQUIRED COMPONENTS Core)
add_executable(qttoy main.cpp)
target_link_libraries(qttoy PRIVATE Qt6::Core)
CMAKE_EOF

cat > "$SRC/main.cpp" <<'CPP_EOF'
#include <QString>
#include <QStringList>
#include <cstdio>

int main() {
    QString text = QStringLiteral("clang-cl x Qt");
    QStringList parts = text.split(QLatin1Char(' '));
    std::printf("parts=%lld last=%s size=%lld\n", static_cast<long long>(parts.size()),
                parts.last().toUtf8().constData(), static_cast<long long>(text.size()));
    return parts.size() == 3 ? 0 : 1;
}
CPP_EOF

{
  echo "# Qt 6.11.2 (win64_msvc2022_64 binaries) consumed by clang-cl 23.1.4."
  echo "# Qt dir: $QT"
  echo "# A toy with find_package(Qt6 COMPONENTS Core) + QString/QStringList: the go/no-go gate,"
  echo "# because the Qt binaries are MSVC-built and clang-cl has to be ABI-compatible with them."
  echo
  echo "## configure"
  python "$HERE/run.py" "$CMAKE" -S "$SRC" -B "$SRC/build" -G Ninja "-DCMAKE_MAKE_PROGRAM=$NINJA" \
      -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH="$QT" "-DCMAKE_CXX_COMPILER=$CC" 2>&1 | tail -6
  echo
  echo "## build"
  python "$HERE/run.py" "$CMAKE" --build "$SRC/build" 2>&1 | tail -6
  echo
  echo "## run (Qt bin on PATH)"
  python "$HERE/run.py" python - "$SRC" "$QT" <<'PY'
import os
import subprocess
import sys

src, qt = sys.argv[1], sys.argv[2]
env = dict(os.environ)
env["PATH"] = os.path.join(qt, "bin") + ";" + env["PATH"]
proc = subprocess.run([os.path.join(src, "build", "qttoy.exe")], capture_output=True, text=True, env=env)
print("rc=%d  stdout=%r  stderr=%r" % (proc.returncode, proc.stdout.strip(), proc.stderr.strip()[:300]))
PY
} > "$OUT/h-qt-abi.txt" 2>&1
cat "$OUT/h-qt-abi.txt"
