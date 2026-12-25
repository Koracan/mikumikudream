# vendored nanoem（MIT，读侧的 PMX/VMD 解析器）的构建接入（票 03 拥有）。
#
# 为什么用 add_subdirectory 而不是 find_package/install：
#   上游静态构建**没有 install 规则**（install() 只写在 nanoem/CMakeLists.txt 的 if(BUILD_SHARED_LIBS) 里），
#   所以只能把它当子目录编进来。
#
# 为什么不让上游的 flag 泄漏：
#   上游根 CMakeLists.txt 的 nanoem_cmake_bootstrap 会在 MSVC 下把 /MD 改成 /MT 并往
#   CMAKE_C_FLAGS_<CONFIG> / CMAKE_CXX_FLAGS_<CONFIG> 里塞 /MP、/EHsc、/W3。我们用 cmake/nanoem_glue.cmake
#   提供最小替身，把这类改动挡在第三方目录作用域里；运行时库一律在 add_subdirectory **之后**逐个 target 强制。
cmake_minimum_required(VERSION 3.20)

# 让本文件既能被 add_subdirectory（正常路径），也能独立 configure（冒烟用）。
if("${CMAKE_SOURCE_DIR}" STREQUAL "${CMAKE_CURRENT_SOURCE_DIR}")
  project(nanoem_vendor LANGUAGES C CXX)
endif()

# 顶层 project() 只声明了 CXX；nanoem 是 C 库，必须显式打开 C 语言（不动顶层 CMakeLists.txt）。
enable_language(C)
set(CMAKE_C_STANDARD 99)

# 上游 vendor/nanoem/CMakeLists.txt 用 configure_file(version.c.in ... @ONLY) 写 nanoemGetVersionString()，
# 里面只有 @NANOEM_VERSION_GIT@ 一个变量 —— 必须先设好，否则留下未替换的 @X@ 会编译失败。
set(NANOEM_VERSION_GIT "30acffaa29f5d2eb9e997d69418f2e4b97b5894f" CACHE STRING "nanoem 上游 commit sha" FORCE)

# 实测可用的配置：-DNANOEM_MINIMAL=ON -DNANOEM_ENABLE_BULLET=OFF -DNANOEM_ENABLE_NMD=OFF
#   * NANOEM_MINIMAL=ON 只构建 nanoem 库本身（不碰 emapp/sapp/sandbox；emapp 是 MPL-2.0，不复制）。
#   * 但 NANOEM_MINIMAL 默认 ON 时**仍会**构建 bullet 物理扩展（nanoem/CMakeLists.txt 里 NANOEM_ENABLE_BULLET 默认 ON），
#     那是本工具链下唯一真失败面（BULLET_INCLUDE_DIR NOTFOUND，NO_DEFAULT_PATH 搜不到我们的 vendored Bullet）。
#   * NMD（protobuf-c）只被 NMD 动作格式需要，VMD 读写在 nanoem.c 里，用不到 —— 关掉就不必引入 protobuf-c 依赖。
set(NANOEM_MINIMAL ON CACHE BOOL "" FORCE)
set(NANOEM_ENABLE_BULLET OFF CACHE BOOL "" FORCE)
set(NANOEM_ENABLE_NMD OFF CACHE BOOL "" FORCE)
set(NANOEM_ENABLE_QT OFF CACHE BOOL "" FORCE)
# 非 Windows 上没有 mbwc.c（那是 Win32 的 MultiByteToWideChar）；上游给 POSIX 的那条是 ext/icu.c，
# 出一份已装好的 ICU 并把四个路径填进上游 find_* 读的缓存变量（它自己的 installer 布局本仓没有）。
if(WIN32)
  set(NANOEM_ENABLE_ICU OFF CACHE BOOL "" FORCE)
else()
  find_package(ICU REQUIRED COMPONENTS uc i18n data)
  set(ICU4C_INCLUDE_DIR "${ICU_INCLUDE_DIRS}" CACHE PATH "" FORCE)
  foreach(_component I18N UC DATA)
    set(ICU4C_${_component}_LIBRARY_RELEASE "${ICU_${_component}_LIBRARY}" CACHE FILEPATH "" FORCE)
    set(ICU4C_${_component}_LIBRARY_DEBUG "${ICU_${_component}_LIBRARY}" CACHE FILEPATH "" FORCE)
  endforeach()
  set(NANOEM_ENABLE_ICU ON CACHE BOOL "" FORCE)
endif()
set(NANOEM_ENABLE_OPENMP OFF CACHE BOOL "" FORCE)
set(NANOEM_ENABLE_LTO OFF CACHE BOOL "" FORCE)
set(NANOEM_ENABLE_FUZZER OFF CACHE BOOL "" FORCE)
set(NANOEM_ENABLE_TEST OFF CACHE BOOL "" FORCE)
# 保留：PMX/VMD 的 mutable API、PMM document、parson JSON 与 Win32 的 CP932<->UTF-16 转换（骨名要用）。
set(NANOEM_ENABLE_MUTABLE ON CACHE BOOL "" FORCE)
set(NANOEM_ENABLE_DOCUMENT ON CACHE BOOL "" FORCE)
set(NANOEM_ENABLE_JSON ON CACHE BOOL "" FORCE)

list(APPEND CMAKE_MODULE_PATH "${CMAKE_CURRENT_SOURCE_DIR}/cmake")
include(nanoem_glue)

# 锁定的 Windows Clang（GNU 前端、MSVC ABI）有 __builtin_expect：用普通变量跳过上游试编，不写缓存。
if(WIN32 AND CMAKE_C_COMPILER_ID STREQUAL "Clang" AND CMAKE_C_SIMULATE_ID STREQUAL "MSVC"
   AND CMAKE_C_COMPILER_FRONTEND_VARIANT STREQUAL "GNU")
  if(NOT DEFINED NANOEM_ENABLE_BRANCH_PREDICTION)
    set(NANOEM_ENABLE_BRANCH_PREDICTION 1)
  endif()
endif()

add_subdirectory("${CMAKE_CURRENT_SOURCE_DIR}/vendor/nanoem" "${CMAKE_CURRENT_BINARY_DIR}/vendor-nanoem")

# 上游的构建脚本会把 /MT 覆盖到我们的 /MD 上（plan §4.2）——在 add_subdirectory 之后逐个 target 强制回来。
# 证据不是 configure 输出，而是链接时没有 LNK2038。
foreach(_nanoem_target nanoem protobuf-c nanoem_fuzz nanoem_fuzz_document nanoem_fuzz_model_pmd
                         nanoem_fuzz_model_pmx nanoem_fuzz_motion_vmd nanoem_fuzz_motion_nmd)
  if(TARGET ${_nanoem_target})
    set_property(TARGET ${_nanoem_target} PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")
    get_target_property(_nanoem_type ${_nanoem_target} TYPE)
    if(_nanoem_type STREQUAL "STATIC_LIBRARY")
      # 静态库默认不导出 include 路径；调用方写 #include <nanoem/nanoem.h>。
      target_include_directories(${_nanoem_target} PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/vendor")
    endif()
  endif()
endforeach()

if(NOT TARGET nanoem)
  message(FATAL_ERROR "nanoem target 没有生成：检查 vendor/nanoem/CMakeLists.txt 与 configure 开关")
endif()

message(STATUS "[mmdm] vendored nanoem (MIT, commit 30acffaa) -> $<TARGET_FILE:nanoem>")
