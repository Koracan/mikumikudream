cmake_minimum_required(VERSION 3.20)

# 依赖通道的注入挂在 project() 最后一步，故在 project() 之前设置；guard 确认那一步跑过。
set(CMAKE_PROJECT_INCLUDE "${CMAKE_CURRENT_SOURCE_DIR}/cmake/mmdm_dep_channel.cmake")

# C 与 CXX 都在顶层 project() 里第一次 enable；注入只挂在这一次调用。
project(MikuMikuDream VERSION 0.2.4 LANGUAGES C CXX)
include("${CMAKE_CURRENT_SOURCE_DIR}/cmake/mmdm_dep_channel_guard.cmake")

# 算子表的形状号是唯一的对外承诺，它的唯一来源就是这一个数；其余都是它的读者。
set(MMDM_API_VERSION 3)
if(NOT MMDM_API_VERSION MATCHES "^[1-9][0-9]*$")
  message(FATAL_ERROR "MMDM_API_VERSION 必须是正整数，现在是 '${MMDM_API_VERSION}'")
endif()

list(APPEND CMAKE_MODULE_PATH "${CMAKE_CURRENT_SOURCE_DIR}/cmake")
include(mmdm_common)
include(mmdm_version)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# cl 默认 /MT；Qt、CPython 与 Bullet 是 /MD，混链报 LNK2038。
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")
mmdm_assert_md_runtime_library()

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "构建类型" FORCE)
endif()

# clangd 只认编译数据库；没有它，LSP 里每个 include 都找不到。
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}")

message(STATUS "MikuMikuDream ${PROJECT_VERSION} | mmdm.api/${MMDM_API_VERSION} | ${CMAKE_BUILD_TYPE} | runtime=${CMAKE_MSVC_RUNTIME_LIBRARY}")

add_subdirectory(third_party/bullet-2.76)
add_subdirectory(third_party/xxhash)
add_subdirectory(third_party/zlib)

foreach(module core runtime io eval physics bake report fixtures cpu_render format)
  if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/${module}/CMakeLists.txt")
    add_subdirectory("src/${module}")
  else()
    message(STATUS "跳过未实现的模块 src/${module}")
  endif()
endforeach()

add_subdirectory(src/session)
add_subdirectory(src/operators)
add_subdirectory(src/host)
add_subdirectory(src/cli)
add_subdirectory(src/mcp)

include(mmdm_qt)
mmdm_setup_qt()
if(MMDM_QT_AVAILABLE)
  add_subdirectory(src/gui)
  if(WIN32)
    add_subdirectory(src/launcher)
  endif()
endif()
