# src/io 的自检程序：把写出的字节按规范解析回来逐字段核对。
add_executable(mmdm_io_selftest io_selftest.cpp)
mmdm_apply_common_settings(mmdm_io_selftest)
target_link_libraries(mmdm_io_selftest PRIVATE mmdm_io)
