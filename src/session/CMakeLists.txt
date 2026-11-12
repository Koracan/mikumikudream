file(GLOB MMDM_SESSION_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_session STATIC ${MMDM_SESSION_SOURCES})

mmdm_apply_common_settings(mmdm_session)

target_include_directories(mmdm_session PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_compile_definitions(mmdm_session PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

target_compile_definitions(mmdm_session PRIVATE MMDM_SESSION_LIBRARY)

# 票 03 起还链 mmdm_cpu_render：这一跑用哪个渲染器落下去之前要问"这一版兑现得了吗 / 它此刻起得来吗"，
# 那件事的唯一答复是渲染器表（cpu_render/renderer_registry.h）。会话问的是名字，不是像素；那边是叶子。
target_link_libraries(mmdm_session PUBLIC mmdm_session_next mmdm_core mmdm_io mmdm_eval mmdm_physics mmdm_report
  mmdm_bake mmdm_cpu_render)

mmdm_register_module(session)
