add_library(mmdm_cpu_render STATIC vertex_format.cpp)

mmdm_apply_common_settings(mmdm_cpu_render)

target_include_directories(mmdm_cpu_render PUBLIC "${CMAKE_SOURCE_DIR}/src")

mmdm_register_module(cpu_render)
