# saba-harness：把 saba（上游 MIT 参考实现）编成 saba_dump.exe。
#
# 目录布局（全部相对本文件）：
#   <repo>/.dsh/vendor/saba-harness/   本文件 + saba_dump.cpp + saba_physics_stub.cpp
#   <repo>/.dsh/vendor/saba/           saba 源码副本（只读上游子集，revision 记在 REVISION.txt）
#   <repo>/third_party/bullet-2.76/    仓库 vendored 的 Bullet 2.76
#
# 两个目标：
#   * saba_dump                        运行用（MMDPhysics 走空实现，见 saba_physics_stub.cpp 的注释）；
#   * saba_mmdphysics_bullet_compile_check
#                                     把**上游原封的** MMDPhysics.cpp 对着 vendored Bullet 2.76
#                                     编一遍（plan §12：这是对 vendoring 的独立交叉验证）。
cmake_minimum_required(VERSION 3.15)
project(saba_harness CXX)

set(CMAKE_CXX_STANDARD 14)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

get_filename_component(HARNESS_DIR "${CMAKE_CURRENT_SOURCE_DIR}" ABSOLUTE)
get_filename_component(REPO_ROOT "${HARNESS_DIR}/../../.." ABSOLUTE)
set(SABA_DIR "${REPO_ROOT}/.dsh/vendor/saba" CACHE PATH "saba source tree (read-only upstream copy)")
set(BULLET_ROOT "${REPO_ROOT}/third_party/bullet-2.76" CACHE PATH "vendored Bullet 2.76 root")

# ---- 前提必须显式检查（缺了要说清缺哪个，别让编译器报一堆找不到头）----
set(SABA_BASE_SOURCES
    Saba/Base/File.cpp
    Saba/Base/Log.cpp
    Saba/Base/Path.cpp
    Saba/Base/Singleton.cpp
    Saba/Base/Time.cpp
    Saba/Base/UnicodeUtil.cpp
)
set(SABA_MMD_SOURCES
    Saba/Model/MMD/MMDIkSolver.cpp
    Saba/Model/MMD/MMDMaterial.cpp
    Saba/Model/MMD/MMDModel.cpp
    Saba/Model/MMD/MMDMorph.cpp
    Saba/Model/MMD/MMDNode.cpp
    Saba/Model/MMD/MMDPhysics.cpp
    Saba/Model/MMD/MMDCamera.cpp
    Saba/Model/MMD/PMDFile.cpp
    Saba/Model/MMD/PMDModel.cpp
    Saba/Model/MMD/PMXFile.cpp
    Saba/Model/MMD/PMXModel.cpp
    Saba/Model/MMD/SjisToUnicode.cpp
    Saba/Model/MMD/VMDAnimation.cpp
    Saba/Model/MMD/VMDCameraAnimation.cpp
    Saba/Model/MMD/VMDFile.cpp
    Saba/Model/MMD/VPDFile.cpp
)
set(SABA_ALL_SOURCES ${SABA_BASE_SOURCES} ${SABA_MMD_SOURCES})
foreach(rel IN LISTS SABA_ALL_SOURCES)
    if(NOT EXISTS "${SABA_DIR}/src/${rel}")
        message(FATAL_ERROR "saba source missing: ${SABA_DIR}/src/${rel} (SABA_DIR=${SABA_DIR})")
    endif()
endforeach()
if(NOT EXISTS "${BULLET_ROOT}/src/btBulletCollisionCommon.h")
    message(FATAL_ERROR "vendored Bullet 2.76 missing: ${BULLET_ROOT}/src/btBulletCollisionCommon.h")
endif()
if(NOT EXISTS "${SABA_DIR}/external/glm/include/glm/glm.hpp")
    message(FATAL_ERROR "glm missing: ${SABA_DIR}/external/glm/include/glm/glm.hpp")
endif()
if(NOT EXISTS "${SABA_DIR}/external/spdlog/include/spdlog/spdlog.h")
    message(FATAL_ERROR "spdlog missing: ${SABA_DIR}/external/spdlog/include/spdlog/spdlog.h")
endif()

set(SABA_INCLUDE_DIRS
    "${SABA_DIR}/src"
    "${SABA_DIR}/external/glm/include"
    "${SABA_DIR}/external/spdlog/include"
)

# ---- 运行用可执行：MMDPhysics.cpp 从列表里去掉，由 saba_physics_stub.cpp 顶替 ----
set(SABA_RUNTIME_SOURCES ${SABA_ALL_SOURCES})
list(REMOVE_ITEM SABA_RUNTIME_SOURCES Saba/Model/MMD/MMDPhysics.cpp)
set(SABA_RUNTIME_PATHS "")
foreach(rel IN LISTS SABA_RUNTIME_SOURCES)
    list(APPEND SABA_RUNTIME_PATHS "${SABA_DIR}/src/${rel}")
endforeach()

add_executable(saba_dump
    saba_dump.cpp
    saba_physics_stub.cpp
    ${SABA_RUNTIME_PATHS}
)
target_include_directories(saba_dump PRIVATE ${SABA_INCLUDE_DIRS} "${BULLET_ROOT}/src")
target_compile_definitions(saba_dump PRIVATE UNICODE _UNICODE)
if(MSVC)
    target_compile_options(saba_dump PRIVATE /MP /W3)
endif()

# ---- 交叉验证目标：上游原封的 MMDPhysics.cpp 对着 vendored Bullet 2.76 编过 ----
add_library(saba_mmdphysics_bullet_compile_check OBJECT
    "${SABA_DIR}/src/Saba/Model/MMD/MMDPhysics.cpp"
)
target_include_directories(saba_mmdphysics_bullet_compile_check PRIVATE ${SABA_INCLUDE_DIRS} "${BULLET_ROOT}/src")
target_compile_definitions(saba_mmdphysics_bullet_compile_check PRIVATE UNICODE _UNICODE)
if(MSVC)
    target_compile_options(saba_mmdphysics_bullet_compile_check PRIVATE /MP /W3)
endif()
