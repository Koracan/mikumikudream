# src/io 的自检程序：把写出的字节按规范解析回来逐字段核对。
add_executable(mmdm_io_selftest io_selftest.cpp pmx_selftest.cpp)
mmdm_apply_common_settings(mmdm_io_selftest)
# PMX 自检用 src/fixtures 的独立字节校验器（不经过写侧代码）。
target_link_libraries(mmdm_io_selftest PRIVATE mmdm_io mmdm_fixtures)
