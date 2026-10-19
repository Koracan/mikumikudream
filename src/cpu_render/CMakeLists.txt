# 渲染那一侧的显示声明、渲染器接口、CPU 光栅化与 PNG 编码。不链 Qt，不依赖会话，也不链算子 API。
file(GLOB MMDM_CPU_RENDER_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_cpu_render STATIC ${MMDM_CPU_RENDER_SOURCES})

mmdm_apply_common_settings(mmdm_cpu_render)

target_include_directories(mmdm_cpu_render PUBLIC "${CMAKE_SOURCE_DIR}/src")

mmdm_register_module(cpu_render)
