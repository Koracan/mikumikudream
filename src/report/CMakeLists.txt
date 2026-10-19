file(GLOB MMDM_REPORT_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_report STATIC ${MMDM_REPORT_SOURCES})

mmdm_apply_common_settings(mmdm_report)

target_include_directories(mmdm_report PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_compile_definitions(mmdm_report PRIVATE
  MMDM_TOOL_NAME="${PROJECT_NAME}"
  MMDM_VERSION="${PROJECT_VERSION}"
  MMDM_BUILD_KIND="${CMAKE_BUILD_TYPE}")

target_link_libraries(mmdm_report PUBLIC mmdm_core mmdm_io mmdm_eval bullet276 mmdm_operators)

mmdm_register_module(report)
