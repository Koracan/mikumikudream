file(GLOB MMDM_SESSION_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_session STATIC ${MMDM_SESSION_SOURCES})

mmdm_apply_common_settings(mmdm_session)

target_include_directories(mmdm_session PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_session PUBLIC mmdm_core mmdm_io mmdm_eval mmdm_report mmdm_cpu_render)
