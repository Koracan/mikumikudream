file(GLOB MMDM_IO_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_io STATIC ${MMDM_IO_SOURCES})

mmdm_apply_common_settings(mmdm_io)

target_include_directories(mmdm_io PUBLIC "${CMAKE_SOURCE_DIR}/src")

mmdm_register_module(io)

#   器械：按名字找的骨与按号找的骨是不是同一根（判据是 tests/test_429_*.py）。它只链 io，不进包。
add_executable(bone_names_test "${CMAKE_SOURCE_DIR}/tests/test_429_a_bone_named_is_the_bone_numbered.cpp")
mmdm_apply_common_settings(bone_names_test)
target_link_libraries(bone_names_test PRIVATE mmdm_io)

if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/selftest/CMakeLists.txt")
  add_subdirectory(selftest)
endif()

add_subdirectory("${CMAKE_SOURCE_DIR}/third_party/nanoem" "${CMAKE_BINARY_DIR}/third_party/nanoem")

target_link_libraries(mmdm_io PUBLIC mmdm_core nanoem mmdm_operators)
