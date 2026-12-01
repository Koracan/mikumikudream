cmake_minimum_required(VERSION 3.15)
project(saba_harness CXX)

set(CMAKE_CXX_STANDARD 14)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

get_filename_component(HARNESS_DIR "${CMAKE_CURRENT_SOURCE_DIR}" ABSOLUTE)
get_filename_component(REPO_ROOT "${HARNESS_DIR}/../../.." ABSOLUTE)
set(SABA_DIR "${REPO_ROOT}/.local/vendor/saba" CACHE PATH "saba source tree (read-only upstream copy)")
set(BULLET_ROOT "${REPO_ROOT}/third_party/bullet-2.76" CACHE PATH "vendored Bullet 2.76 root")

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

add_library(saba_mmdphysics_bullet_compile_check OBJECT
    "${SABA_DIR}/src/Saba/Model/MMD/MMDPhysics.cpp"
)
target_include_directories(saba_mmdphysics_bullet_compile_check PRIVATE ${SABA_INCLUDE_DIRS} "${BULLET_ROOT}/src")
target_compile_definitions(saba_mmdphysics_bullet_compile_check PRIVATE UNICODE _UNICODE)
if(MSVC)
    target_compile_options(saba_mmdphysics_bullet_compile_check PRIVATE /MP /W3)
endif()

# gcc 把 Bullet 头里那几处 inline 虚函数也落成弱定义，链接期就要求那几份 .cpp；cl 不落，MSVC 那边不编。
if(NOT MSVC)
  file(GLOB_RECURSE BULLET_SOURCES
    "${BULLET_ROOT}/src/LinearMath/*.cpp"
    "${BULLET_ROOT}/src/BulletCollision/*.cpp"
    "${BULLET_ROOT}/src/BulletDynamics/*.cpp")
  target_sources(saba_dump PRIVATE ${BULLET_SOURCES})
  target_compile_options(saba_dump PRIVATE -Wno-narrowing)
endif()
