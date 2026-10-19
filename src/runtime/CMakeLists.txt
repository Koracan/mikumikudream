file(GLOB MMDM_RUNTIME_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_runtime STATIC ${MMDM_RUNTIME_SOURCES})

mmdm_apply_common_settings(mmdm_runtime)

target_include_directories(mmdm_runtime PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_runtime PUBLIC mmdm_core mmdm_operators bullet276)

target_compile_definitions(mmdm_runtime PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

mmdm_register_module(runtime)

mmdm_apply_baked_python_home(mmdm_runtime)
