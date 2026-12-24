file(GLOB MMDM_CPU_RENDER_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")
file(GLOB MMDM_CPU_RENDER_MODULES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cppm")

add_library(mmdm_cpu_render STATIC ${MMDM_CPU_RENDER_SOURCES})

mmdm_add_modules(mmdm_cpu_render PUBLIC ${MMDM_CPU_RENDER_MODULES})

mmdm_apply_common_settings(mmdm_cpu_render)

target_include_directories(mmdm_cpu_render PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_cpu_render PUBLIC mmdm_core)
