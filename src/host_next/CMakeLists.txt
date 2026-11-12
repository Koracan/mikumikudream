file(GLOB MMDM_HOST_NEXT_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_host_next STATIC ${MMDM_HOST_NEXT_SOURCES})

mmdm_apply_common_settings(mmdm_host_next)

target_include_directories(mmdm_host_next PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_host_next PUBLIC
  mmdm_operators_next
  mmdm_session_next
)
