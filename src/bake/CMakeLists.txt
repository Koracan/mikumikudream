file(GLOB MMDM_BAKE_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_bake STATIC ${MMDM_BAKE_SOURCES})

mmdm_apply_common_settings(mmdm_bake)

target_include_directories(mmdm_bake PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_compile_definitions(mmdm_bake PRIVATE
  MMDM_TOOL_NAME="${PROJECT_NAME}"
  MMDM_VERSION="${PROJECT_VERSION}"
  MMDM_BUILD_KIND="${CMAKE_BUILD_TYPE}")

target_link_libraries(mmdm_bake PUBLIC mmdm_core mmdm_io mmdm_eval mmdm_physics mmdm_report
  mmdm_operators)

mmdm_register_module(bake)
