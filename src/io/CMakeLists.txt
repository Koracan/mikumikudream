
file(GLOB MMDM_IO_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_io STATIC ${MMDM_IO_SOURCES})

mmdm_apply_common_settings(mmdm_io)

target_include_directories(mmdm_io PUBLIC "${CMAKE_SOURCE_DIR}/src")

mmdm_register_module(io)

if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/selftest/CMakeLists.txt")
  add_subdirectory(selftest)
endif()

# MultiThreadedDLL（见 third_party/nanoem/README.md）。
add_subdirectory("${CMAKE_SOURCE_DIR}/third_party/nanoem" "${CMAKE_BINARY_DIR}/third_party/nanoem")

target_link_libraries(mmdm_io PUBLIC mmdm_core nanoem)
