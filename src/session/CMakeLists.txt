file(GLOB MMDM_SESSION_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_session STATIC ${MMDM_SESSION_SOURCES})

mmdm_apply_common_settings(mmdm_session)

target_include_directories(mmdm_session PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_compile_definitions(mmdm_session PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

target_compile_definitions(mmdm_session PRIVATE MMDM_SESSION_LIBRARY)

target_link_libraries(mmdm_session PUBLIC mmdm_operators mmdm_core mmdm_io mmdm_eval mmdm_physics mmdm_report)

mmdm_register_module(session)
