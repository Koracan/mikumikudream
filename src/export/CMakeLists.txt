file(GLOB MMDM_EXPORT_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_export STATIC ${MMDM_EXPORT_SOURCES})

mmdm_apply_common_settings(mmdm_export)

target_include_directories(mmdm_export PUBLIC "${CMAKE_SOURCE_DIR}/src")

mmdm_register_module(export)

set(QUIET ON)            # 否则 alembic 会 SET(CMAKE_VERBOSE_MAKEFILE TRUE)，104 TU 的命令行刷屏
set(BUILD_TESTING OFF)   # 不给我们的构建加 CTest 目标；Imath 也因为它不当子项目而跳过 ImathTest
set(PYTHON OFF)          # PyImath 的 boost 绑定
set(PYBIND11 OFF)        # PyImath 的 pybind11 绑定
set(BUILD_WEBSITE OFF)
set(IMATH_INSTALL ON)
set(BUILD_SHARED_LIBS OFF)
add_subdirectory("${CMAKE_SOURCE_DIR}/third_party/imath" "${CMAKE_BINARY_DIR}/third_party/imath")

target_include_directories(Imath INTERFACE "$<BUILD_INTERFACE:${CMAKE_SOURCE_DIR}/third_party/imath/src>")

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

file(GLOB_RECURSE MMDM_ALEMBIC_CPP "${CMAKE_SOURCE_DIR}/third_party/alembic/lib/Alembic/*.cpp")
list(LENGTH MMDM_ALEMBIC_CPP MMDM_ALEMBIC_CPP_COUNT)
if(MMDM_ALEMBIC_CPP_COUNT LESS 100)
  message(FATAL_ERROR "vendored Alembic 源码不完整：lib/Alembic 下只找到 ${MMDM_ALEMBIC_CPP_COUNT} 个 .cpp")
endif()

# 运行时库：第三方自带的构建脚本常常自己塞 /MT，这里统一成 /MD。
if(MSVC)
  foreach(tgt IN ITEMS Imath Alembic)
    if(TARGET ${tgt})
      set_property(TARGET ${tgt} PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")
    else()
      message(FATAL_ERROR "vendored target ${tgt} 不存在，第三方构建脚本变了？")
    endif()
  endforeach()
endif()

target_link_libraries(mmdm_export PUBLIC Alembic Imath::Imath)

target_link_libraries(mmdm_export PUBLIC mmdm_io)

# 票 04：算子 API 那个叶子库（mmdm_operators）—— 这一层的日志前缀（log_line）、参数类型那几张名字、
# 算子声明那几个类型都出自它。它一条边都不指回来（它只链 mmdm_core），于是"实现库依赖算子 API"
# 在库图里是一条看得见的单向边。

target_link_libraries(mmdm_export PUBLIC mmdm_eval mmdm_physics mmdm_report mmdm_operators)

target_compile_definitions(mmdm_export PRIVATE
  MMDM_TOOL_NAME="${PROJECT_NAME}"
  MMDM_VERSION="${PROJECT_VERSION}"
  MMDM_BUILD_KIND="${CMAKE_BUILD_TYPE}")

message(STATUS "mmdm_export: ${MMDM_ALEMBIC_CPP_COUNT} 个 vendored Alembic .cpp -> STATIC Alembic + Imath")
