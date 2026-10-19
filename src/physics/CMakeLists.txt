file(GLOB MMDM_PHYSICS_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_physics STATIC ${MMDM_PHYSICS_SOURCES})

mmdm_apply_common_settings(mmdm_physics)

target_include_directories(mmdm_physics PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_physics PUBLIC mmdm_core bullet276 mmdm_operators PRIVATE mmdm_io)

mmdm_register_module(physics)
