file(GLOB MMDM_CORE_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_core STATIC ${MMDM_CORE_SOURCES})

mmdm_apply_common_settings(mmdm_core)

target_include_directories(mmdm_core PUBLIC "${CMAKE_SOURCE_DIR}/src")

mmdm_register_module(core)
