file(GLOB MMDM_FORMAT_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_format STATIC ${MMDM_FORMAT_SOURCES})

mmdm_apply_common_settings(mmdm_format)

target_include_directories(mmdm_format PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_format PUBLIC mmdm_io zlib)
