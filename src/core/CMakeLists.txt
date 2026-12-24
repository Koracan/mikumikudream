file(GLOB MMDM_CORE_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")
file(GLOB MMDM_CORE_MODULES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cppm")

add_library(mmdm_core STATIC ${MMDM_CORE_SOURCES})

mmdm_add_modules(mmdm_core PUBLIC ${MMDM_CORE_MODULES})

mmdm_apply_common_settings(mmdm_core)

target_include_directories(mmdm_core PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_core PUBLIC xxhash)

add_executable(hash_kernels_test "${CMAKE_SOURCE_DIR}/tests/modules/test_79_hash_kernels.cpp")
mmdm_apply_common_settings(hash_kernels_test)
target_link_libraries(hash_kernels_test PRIVATE mmdm_core)

add_executable(key_map_height_test "${CMAKE_SOURCE_DIR}/tests/modules/test_80_key_map_height.cpp")
mmdm_apply_common_settings(key_map_height_test)
target_link_libraries(key_map_height_test PRIVATE mmdm_core)
