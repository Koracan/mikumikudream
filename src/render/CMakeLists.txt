# render_frame 那一条算子的会话那一路与渲染器表的读者。方向是 render -> session。
file(GLOB MMDM_RENDER_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_render STATIC ${MMDM_RENDER_SOURCES})

mmdm_apply_common_settings(mmdm_render)

target_include_directories(mmdm_render PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_render PUBLIC mmdm_operators mmdm_session mmdm_cpu_render mmdm_report)

mmdm_register_module(render)
