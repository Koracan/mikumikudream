# vendored xxHash 0.8.3（BSD-2-Clause）：值的身份（ADR 0066）。
# 来源、pin 与逐文件 sha256 见同目录 PROVENANCE.txt，许可正文是同目录 LICENSE。
#
# 上游 xxhash.h 没有运行期派发（那一层是 xxh_x86dispatch.c，本目录没有 vendor 它）：这一版取哪条指令由
# 编译期决定。这里不传 -mavx2 / /arch:AVX2，于是 x86-64 上是 SSE2——每台 x86-64 都有它；AVX2 只值约 3%
# 的一次编辑时间，却会在没有 AVX2 的机器上变成非法指令。
add_library(xxhash STATIC
  "${CMAKE_CURRENT_SOURCE_DIR}/vendor/xxhash.c"
)

mmdm_set_runtime_library(xxhash)
target_include_directories(xxhash SYSTEM PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/vendor")

if(MSVC)
  target_compile_options(xxhash PRIVATE /utf-8)
endif()
