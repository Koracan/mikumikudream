file(GLOB MMDM_FORMAT_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")
file(GLOB MMDM_FORMAT_MODULES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cppm")

add_library(mmdm_format STATIC ${MMDM_FORMAT_SOURCES})

mmdm_add_modules(mmdm_format PUBLIC ${MMDM_FORMAT_MODULES})

mmdm_apply_common_settings(mmdm_format)

target_include_directories(mmdm_format PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_format PUBLIC mmdm_io zlib)
