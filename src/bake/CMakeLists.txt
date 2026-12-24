file(GLOB MMDM_BAKE_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")
file(GLOB MMDM_BAKE_MODULES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cppm")

add_library(mmdm_bake STATIC ${MMDM_BAKE_SOURCES})

mmdm_add_modules(mmdm_bake PUBLIC ${MMDM_BAKE_MODULES})

mmdm_apply_common_settings(mmdm_bake)

target_include_directories(mmdm_bake PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_compile_definitions(mmdm_bake PRIVATE MMDM_BUILD_KIND="${CMAKE_BUILD_TYPE}")

target_link_libraries(mmdm_bake PUBLIC mmdm_core mmdm_io mmdm_eval mmdm_physics mmdm_report)
target_link_libraries(mmdm_bake PRIVATE mmdm_version)
