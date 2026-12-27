file(GLOB MMDM_REPORT_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")
file(GLOB MMDM_REPORT_MODULES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cppm")

add_library(mmdm_report STATIC ${MMDM_REPORT_SOURCES})

mmdm_add_modules(mmdm_report PUBLIC ${MMDM_REPORT_MODULES}
  EXTRA_EMBED "${MMDM_GENERATED_DIR}/mmdm_version.h")

mmdm_apply_common_settings(mmdm_report)

target_include_directories(mmdm_report PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_report PUBLIC mmdm_core mmdm_io mmdm_physics mmdm_version)
