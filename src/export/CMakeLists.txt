# src/export/：ABC 写出（票 07 拥有本文件）。
#
# vendored Alembic 1.8.12 + Imath 3.2.1 在这里用 add_subdirectory 接进来（静态、仅 Ogawa 后端）。
# 顶层 CMakeLists.txt 只 add_subdirectory(third_party/bullet-2.76)，别的第三方库由用到它的模块
# 自己接入 —— 与票 03 接 nanoem 的做法一致（plan §2：不要碰顶层 CMakeLists.txt）。
#
# 为什么这么接：Alembic 的 CMakeLists 自带一套 install/export/option，静态构建没有 install 规则也
# 不需要；它自己的 /EHsc、DEFINITIONS、CMAKE_MODULE_PATH 折腾被挡在 third_party/alembic 的目录
# 作用域里，不外泄。开关照抄 .scratch/cli-bake-pipeline/recon/abc-recon.md §2.2 实测配方。
file(GLOB MMDM_EXPORT_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_export STATIC ${MMDM_EXPORT_SOURCES})

mmdm_apply_common_settings(mmdm_export)

# 别的模块 #include "export/abc_file.h"
target_include_directories(mmdm_export PUBLIC "${CMAKE_SOURCE_DIR}/src")

# 登记给 CLI 链接（plan §2）：abc_selftest 算子靠静态初始化期注册，需要 /WHOLEARCHIVE。
mmdm_register_module(export)

# ---------------------------------------------------------------------------
# vendored Imath 3.2.1（Alembic 的硬依赖：公共头直接 include Imath，且 LINK_PUBLIC Imath::Imath，
# 没有任何可关闭的开关 —— recon §1.3）
# ---------------------------------------------------------------------------
# 下面这些是普通变量，在被 add_subdirectory 之前设好；alembic 的 CMAKE_MINIMUM_REQUIRED(3.29) 让
# CMP0077 是 NEW，所以子目录里的 option() 不会覆盖它们。
set(QUIET ON)            # 否则 alembic 会 SET(CMAKE_VERBOSE_MAKEFILE TRUE)，104 TU 的命令行刷屏
set(BUILD_TESTING OFF)   # 不给我们的构建加 CTest 目标；Imath 也因为它不当子项目而跳过 ImathTest
set(PYTHON OFF)          # PyImath 的 boost 绑定
set(PYBIND11 OFF)        # PyImath 的 pybind11 绑定
set(BUILD_WEBSITE OFF)
# IMATH_INSTALL 必须保持 ON（默认值）：Imath 的 install/export 规则被它 gate 住，而
# Alembic 的 lib/Alembic/CMakeLists.txt 里有 install(EXPORT AlembicTargets) 与 export(TARGETS Alembic)，
# 一旦 Imath 没有进入任何 export set，configure 就会报
#   "export called with target Alembic which requires target Imath that is not in any export set"。
# 我们从没跑过 cmake --install，所以这些 install 规则只是让 configure 过得去。
set(IMATH_INSTALL ON)
# Imath 必须是**静态**库：recon §2.1 的配方就是 -DBUILD_SHARED_LIBS=OFF；动态构建会带上
# IMATH_DLL 与一个运行时要找的 Imath-3_2.dll（单文件 exe 的承诺就没了）。Imath 自己的
# config/ImathSetup.cmake 里 option(BUILD_SHARED_LIBS ... ON) 在 CMP0077 NEW 下不覆盖这里的值。
set(BUILD_SHARED_LIBS OFF)
add_subdirectory("${CMAKE_SOURCE_DIR}/third_party/imath" "${CMAKE_BINARY_DIR}/third_party/imath")

# Alembic 的公共头用**安装布局**的写法 include Imath（"#include <Imath/half.h>"，见
# lib/Alembic/Util/Foundation.h:45），而 Imath 在 add_subdirectory 形态下只导出
# $<BUILD_INTERFACE:${CMAKE_CURRENT_SOURCE_DIR}>（= third_party/imath/src/Imath，供 "<ImathVec.h>" 用）。
# 补上安装布局的等价根目录 third_party/imath/src，否则 103 个 TU 全在 Foundation.h 上 C1083。
target_include_directories(Imath INTERFACE "$<BUILD_INTERFACE:${CMAKE_SOURCE_DIR}/third_party/imath/src>")

# ---------------------------------------------------------------------------
# vendored Alembic 1.8.12
# ---------------------------------------------------------------------------
set(USE_ARNOLD OFF)
set(USE_BINARIES OFF)
set(USE_EXAMPLES OFF)
set(USE_HDF5 OFF)        # Ogawa 是内建后端，不需要 HDF5/zlib
set(USE_MAYA OFF)
set(USE_PRMAN OFF)
set(USE_PYALEMBIC OFF)
set(USE_TESTS OFF)
set(ALEMBIC_BUILD_LIBS ON)
set(ALEMBIC_SHARED_LIBS OFF)
set(ALEMBIC_DEBUG_WARNINGS_AS_ERRORS OFF)
add_subdirectory("${CMAKE_SOURCE_DIR}/third_party/alembic" "${CMAKE_BINARY_DIR}/third_party/alembic")

# vendoring 完整性：官方 1.8.12 的 lib/Alembic 下 103 个 .cpp（recon §1.4/§2.2 的 104 个编译单元里
# 含 1 个生成/其它来源）。少了一大截就说明 vendored 源码被删过，直接 configure 失败。
file(GLOB_RECURSE MMDM_ALEMBIC_CPP "${CMAKE_SOURCE_DIR}/third_party/alembic/lib/Alembic/*.cpp")
list(LENGTH MMDM_ALEMBIC_CPP MMDM_ALEMBIC_CPP_COUNT)
if(MMDM_ALEMBIC_CPP_COUNT LESS 100)
  message(FATAL_ERROR "vendored Alembic 源码不完整：lib/Alembic 下只找到 ${MMDM_ALEMBIC_CPP_COUNT} 个 .cpp")
endif()

# ---------------------------------------------------------------------------
# 运行时库：第三方自带的构建脚本常常自己塞 /MT（票 01 与 nanoem 都踩过，plan §4.2），
# **必须在 add_subdirectory 之后强制**，并以「链接不报 LNK2038」为证（tests 里 mmdm 能链出来就是证据）。
# ---------------------------------------------------------------------------
if(MSVC)
  foreach(tgt IN ITEMS Imath Alembic)
    if(TARGET ${tgt})
      set_property(TARGET ${tgt} PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")
    else()
      message(FATAL_ERROR "vendored target ${tgt} 不存在，第三方构建脚本变了？")
    endif()
  endforeach()
endif()

# Alembic 的 PUBLIC 头里要 Imath；Imath::Imath 由 Alembic 的 LINK_PUBLIC 传递过来，这里再显式写一次
# 是为了让 mmdm_export 自己也能直接 include <Imath/ImathVec.h>。
target_link_libraries(mmdm_export PUBLIC Alembic Imath::Imath)

# abc_selftest --model 要读真模型（PMX）来验「真资产的面绕向」，所以本模块依赖读侧。
# 方向是对的（export 依赖 io/core），且模块循环里 src/io 排在 src/export 之前，target 已存在。
target_link_libraries(mmdm_export PUBLIC mmdm_io)

# export_abc（t07b）自己接线：逐帧求值（eval）+ 真实物理（physics）+ manifest（report）。
# **没有模块环**：eval/physics/report 三个都不依赖 export（CMAKE_SOURCE_DIR/src 的注册顺序里
# export 排在它们之后，靠 mmdm_register_module 的 WHOLEARCHIVE 链接保证静态注册不被丢掉）。
# 注意：bake（票 06）是**别人**的目录，这里不碰，也不依赖它。
target_link_libraries(mmdm_export PUBLIC mmdm_eval mmdm_physics mmdm_report)

# manifest 的 tool 段（名字/版本/构建类型）必须与顶层 project() 同源；mmdm_report 里那份是 PRIVATE
# 的，这里按同一套宏名再写一次（值同样来自顶层 CMakeLists.txt，不存在第二处字面量）。
# MMDM_TOOL_NAME 让 manifest.h 的 kToolName 也取到同一个名字。
target_compile_definitions(mmdm_export PRIVATE
  MMDM_TOOL_NAME="${PROJECT_NAME}"
  MMDM_VERSION="${PROJECT_VERSION}"
  MMDM_BUILD_KIND="${CMAKE_BUILD_TYPE}")

message(STATUS "mmdm_export: ${MMDM_ALEMBIC_CPP_COUNT} 个 vendored Alembic .cpp -> STATIC Alembic + Imath")
