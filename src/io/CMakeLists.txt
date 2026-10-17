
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

# 票 04：算子 API 那个叶子库（mmdm_operators）—— 这一层的日志前缀（log_line）、参数类型那几张名字、
# 算子声明那几个类型都出自它。它一条边都不指回来（它只链 mmdm_core），于是"实现库依赖算子 API"
# 在库图里是一条看得见的单向边。

target_link_libraries(mmdm_io PUBLIC mmdm_core nanoem mmdm_operators)
