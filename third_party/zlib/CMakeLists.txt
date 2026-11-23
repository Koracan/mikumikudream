# vendored zlib 1.3.1（Zlib）：工程文件正文的熵编码。
# 来源、pin 与逐文件 sha256 见同目录 PROVENANCE.txt，许可正文是同目录 LICENSE。
#
# 只取 deflate/inflate 那条线：gz* 与示例不进仓库，本仓只要 compress2 / uncompress 两个入口。
add_library(zlib STATIC
  "${CMAKE_CURRENT_SOURCE_DIR}/vendor/adler32.c"
  "${CMAKE_CURRENT_SOURCE_DIR}/vendor/compress.c"
  "${CMAKE_CURRENT_SOURCE_DIR}/vendor/crc32.c"
  "${CMAKE_CURRENT_SOURCE_DIR}/vendor/deflate.c"
  "${CMAKE_CURRENT_SOURCE_DIR}/vendor/inffast.c"
  "${CMAKE_CURRENT_SOURCE_DIR}/vendor/inflate.c"
  "${CMAKE_CURRENT_SOURCE_DIR}/vendor/inftrees.c"
  "${CMAKE_CURRENT_SOURCE_DIR}/vendor/trees.c"
  "${CMAKE_CURRENT_SOURCE_DIR}/vendor/uncompr.c"
  "${CMAKE_CURRENT_SOURCE_DIR}/vendor/zutil.c"
)

mmdm_set_runtime_library(zlib)
target_include_directories(zlib SYSTEM PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/vendor")

if(MSVC)
  target_compile_options(zlib PRIVATE /utf-8)
endif()
