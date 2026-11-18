include_guard(GLOBAL)

set(MMDM_VERSION_TEMPLATE_DIR "${CMAKE_CURRENT_LIST_DIR}")

if(PROJECT_VERSION_TWEAK STREQUAL "")
  set(MMDM_VERSION_TWEAK "0")
else()
  set(MMDM_VERSION_TWEAK "${PROJECT_VERSION_TWEAK}")
endif()
set(MMDM_GENERATED_DIR "${CMAKE_BINARY_DIR}/generated")
file(MAKE_DIRECTORY "${MMDM_GENERATED_DIR}")

configure_file("${CMAKE_CURRENT_LIST_DIR}/mmdm_version.h.in"
               "${MMDM_GENERATED_DIR}/mmdm_version.h" @ONLY)

add_library(mmdm_version INTERFACE)
target_include_directories(mmdm_version INTERFACE "${MMDM_GENERATED_DIR}")

if(WIN32)
  enable_language(RC)

  file(STRINGS "${CMAKE_SOURCE_DIR}/LICENSE" _mmdm_copyright_line REGEX "^Copyright ")
  string(REPLACE "\r" "" _mmdm_copyright_line "${_mmdm_copyright_line}")
  if(NOT _mmdm_copyright_line MATCHES "^Copyright [(]c[)] [0-9]+ (.+)")
    message(FATAL_ERROR "LICENSE 里读不出 'Copyright (c) <年> <持有者>' 这一行，版本资源没有作者可写")
  endif()
  set(MMDM_COMPANY "${CMAKE_MATCH_1}")
  set(MMDM_COPYRIGHT "MIT License; ${_mmdm_copyright_line}")
endif()

function(mmdm_attach_version_resource target description)
  if(NOT WIN32)
    return()
  endif()
  get_target_property(_mmdm_kind ${target} TYPE)
  if(NOT _mmdm_kind STREQUAL "EXECUTABLE")
    message(FATAL_ERROR "mmdm_attach_version_resource(${target})：版本资源只挂在可执行文件上")
  endif()
  set(MMDM_RC_DESCRIPTION "${description}")
  set(MMDM_RC_ORIGINAL_NAME "${target}${CMAKE_EXECUTABLE_SUFFIX}")
  set(_mmdm_rc "${MMDM_GENERATED_DIR}/${target}_version.rc")
  configure_file("${MMDM_VERSION_TEMPLATE_DIR}/mmdm_version.rc.in" "${_mmdm_rc}" @ONLY)
  target_sources(${target} PRIVATE "${_mmdm_rc}")
endfunction()
