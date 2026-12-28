file(GLOB MMDM_CLI_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_executable(mmdm ${MMDM_CLI_SOURCES})
mmdm_attach_clifront(mmdm)
mmdm_attach_package_dependencies(mmdm lib python)
mmdm_apply_common_settings(mmdm)
mmdm_attach_version_resource(mmdm "MikuMikuDream command line")

target_link_libraries(mmdm PRIVATE
  mmdm_host
  mmdm_operators
  mmdm_session
  mmdm_version
)

target_link_libraries(mmdm PRIVATE
  mmdm_python_host
  Python3::Python
)

if(NOT MMDM_PYTHON_ROOT)
  set(MMDM_PYTHON_ROOT "${Python3_ROOT_DIR}")
endif()
if(NOT MMDM_PYTHON_ROOT OR NOT IS_DIRECTORY "${MMDM_PYTHON_ROOT}")
  message(FATAL_ERROR
    "需要 MMDM_PYTHON_ROOT（Python 安装前缀，用作解释器 home）。mise run build 会传，或自己 -DMMDM_PYTHON_ROOT=...")
endif()

if(WIN32)
  file(GLOB MMDM_PYTHON_DLLS "${MMDM_PYTHON_ROOT}/python3*.dll" "${MMDM_PYTHON_ROOT}/DLLs/python3*.dll")
  if(NOT MMDM_PYTHON_DLLS)
    message(FATAL_ERROR "在 ${MMDM_PYTHON_ROOT} 里找不到 python3*.dll，mmdm.exe 运行时加载不了 CPython")
  endif()
  foreach(dll IN LISTS MMDM_PYTHON_DLLS)
    add_custom_command(TARGET mmdm POST_BUILD
      COMMAND ${CMAKE_COMMAND} -E copy_if_different "${dll}" "$<TARGET_FILE_DIR:mmdm>"
      COMMENT "copy ${dll} next to mmdm.exe")
  endforeach()
endif()
