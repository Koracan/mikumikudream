file(GLOB MMDM_SESSION_NEXT_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_session_next STATIC ${MMDM_SESSION_NEXT_SOURCES})

mmdm_apply_common_settings(mmdm_session_next)

target_include_directories(mmdm_session_next PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_session_next PUBLIC mmdm_core mmdm_io mmdm_eval mmdm_report mmdm_cpu_render)
