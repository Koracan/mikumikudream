file(GLOB MMDM_CPU_RENDER_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_cpu_render STATIC ${MMDM_CPU_RENDER_SOURCES})

mmdm_apply_common_settings(mmdm_cpu_render)

target_include_directories(mmdm_cpu_render PUBLIC "${CMAKE_SOURCE_DIR}/src")

mmdm_register_module(cpu_render)
