file(GLOB MMDM_CONTROL_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_control STATIC ${MMDM_CONTROL_SOURCES})

mmdm_apply_common_settings(mmdm_control)

target_include_directories(mmdm_control PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_control PUBLIC mmdm_io mmdm_operators mmdm_session)

if(WIN32)
  target_link_libraries(mmdm_control PUBLIC ws2_32)
endif()

mmdm_register_module(control)
