cmake_minimum_required(VERSION 3.28)

project(MikuMikuDream VERSION 0.2.5 LANGUAGES C CXX)

if(WIN32)
  set(MMDM_MSVC_ROOT "$ENV{VCToolsInstallDir}" CACHE PATH "MSVC toolset used for runtime deployment")
endif()

# llvm-ar qcs 已写符号表，省去每个静态库一次 llvm-ranlib 启动。
if(WIN32)
  get_filename_component(_mmdm_ar_name "${CMAKE_AR}" NAME)
  get_filename_component(_mmdm_ranlib_name "${CMAKE_RANLIB}" NAME)
  string(TOLOWER "${_mmdm_ar_name}" _mmdm_ar_name)
  string(TOLOWER "${_mmdm_ranlib_name}" _mmdm_ranlib_name)
  if(_mmdm_ar_name MATCHES "^llvm-ar(\\.exe)?$"
     AND _mmdm_ranlib_name MATCHES "^llvm-ranlib(\\.exe)?$")
    foreach(_mmdm_lang IN ITEMS C CXX)
      if(CMAKE_${_mmdm_lang}_ARCHIVE_CREATE STREQUAL "<CMAKE_AR> qc <TARGET> <LINK_FLAGS> <OBJECTS>"
         AND CMAKE_${_mmdm_lang}_ARCHIVE_FINISH STREQUAL "<CMAKE_RANLIB> <TARGET>"
         AND NOT DEFINED CACHE{CMAKE_${_mmdm_lang}_ARCHIVE_CREATE}
         AND NOT DEFINED CACHE{CMAKE_${_mmdm_lang}_ARCHIVE_FINISH})
        set(CMAKE_${_mmdm_lang}_ARCHIVE_CREATE "<CMAKE_AR> qcs <TARGET> <LINK_FLAGS> <OBJECTS>")
        set(CMAKE_${_mmdm_lang}_ARCHIVE_FINISH "")
      endif()
    endforeach()
  endif()
  unset(_mmdm_ar_name)
  unset(_mmdm_ranlib_name)
  unset(_mmdm_lang)
endif()

# 算子表的形状号是唯一的对外承诺，它的唯一来源就是这一个数；其余都是它的读者。
set(MMDM_API_VERSION 4)
if(NOT MMDM_API_VERSION MATCHES "^[1-9][0-9]*$")
  message(FATAL_ERROR "MMDM_API_VERSION 必须是正整数，现在是 '${MMDM_API_VERSION}'")
endif()

list(APPEND CMAKE_MODULE_PATH "${CMAKE_CURRENT_SOURCE_DIR}/cmake")
include(mmdm_common)
include(mmdm_version)

set(CMAKE_CXX_STANDARD 23)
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

set(CMAKE_CXX_SCAN_FOR_MODULES OFF)
add_subdirectory(third_party/bullet-2.76)
add_subdirectory(third_party/xxhash)
add_subdirectory(third_party/zlib)
add_subdirectory(third_party/cli11)
set(CMAKE_CXX_SCAN_FOR_MODULES ON)
add_subdirectory(src/clifront)

foreach(module core runtime io eval physics bake report fixtures cpu_render format)
  if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/${module}/CMakeLists.txt")
    add_subdirectory("src/${module}")
  else()
    message(STATUS "跳过未实现的模块 src/${module}")
  endif()
endforeach()

add_subdirectory(src/session)
add_subdirectory(src/operators)
mmdm_find_python3()
add_subdirectory(src/host)
add_subdirectory(src/cli)
add_subdirectory(src/mcp)

include(mmdm_qt)
mmdm_setup_qt()
if(MMDM_QT_AVAILABLE)
  mmdm_find_qt_packages()
  add_subdirectory(src/gui)
  if(WIN32)
    add_subdirectory(src/launcher)
  endif()
endif()
