file(GLOB MMDM_CLI_NEXT_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_executable(mmdm_next ${MMDM_CLI_NEXT_SOURCES})
mmdm_apply_common_settings(mmdm_next)

target_compile_definitions(mmdm_next PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

#   这棵影子树只认识新三层：会话、算子、宿主。它的链接行里不出现 mmdm_session / mmdm_operators / mmdm_control ——
#   那三个库是下一票要删的东西，这一枚可执行文件存在的意义之一就是不经过它们。
target_link_libraries(mmdm_next PRIVATE
  mmdm_host_next
  mmdm_operators_next
  mmdm_session_next
)

#   一段脚本要解释器：这一枚带的模块是它自己的（cli_next/python_module.cpp），解释器与名空间在宿主那一层。
find_package(Python3 COMPONENTS Development REQUIRED)
target_link_libraries(mmdm_next PRIVATE
  mmdm_python_host
  Python3::Python
)

if(NOT MMDM_PYTHON_ROOT)
  set(MMDM_PYTHON_ROOT "${Python3_ROOT_DIR}")
endif()
if(NOT MMDM_PYTHON_ROOT OR NOT IS_DIRECTORY "${MMDM_PYTHON_ROOT}")
  message(FATAL_ERROR
    "需要 MMDM_PYTHON_ROOT（Python 安装前缀，用作解释器 home）。tools/build.bat 会传，或自己 -DMMDM_PYTHON_ROOT=...")
endif()

if(WIN32)
  file(GLOB MMDM_PYTHON_DLLS "${MMDM_PYTHON_ROOT}/python3*.dll" "${MMDM_PYTHON_ROOT}/DLLs/python3*.dll")
  if(NOT MMDM_PYTHON_DLLS)
    message(FATAL_ERROR "在 ${MMDM_PYTHON_ROOT} 里找不到 python3*.dll，mmdm_next.exe 运行时加载不了 CPython")
  endif()
  foreach(dll IN LISTS MMDM_PYTHON_DLLS)
    add_custom_command(TARGET mmdm_next POST_BUILD
      COMMAND ${CMAKE_COMMAND} -E copy_if_different "${dll}" "$<TARGET_FILE_DIR:mmdm_next>"
      COMMENT "copy ${dll} next to mmdm_next.exe")
  endforeach()
endif()
