add_executable(mmdm main.cpp embedded_python.cpp api_json.cpp)

mmdm_apply_common_settings(mmdm)

# --api-json 报的那一份版本必须与 --version / manifest 是**同一个** MMDM_VERSION
# （照 src/gui/CMakeLists.txt 的既有做法；不烘进去的话那份文档里会是另一处版本字面量）。
target_compile_definitions(mmdm PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

set(MMDM_ALL_LIBS mmdm_operators ${MMDM_MODULE_LIBS})

target_link_libraries(mmdm PRIVATE ${MMDM_ALL_LIBS})

if(MSVC)
  foreach(lib IN LISTS MMDM_ALL_LIBS)
    target_link_options(mmdm PRIVATE "/WHOLEARCHIVE:$<TARGET_FILE:${lib}>")
  endforeach()
endif()

find_package(Python3 COMPONENTS Development REQUIRED)
target_link_libraries(mmdm PRIVATE Python3::Python)

if(NOT MMDM_PYTHON_ROOT)
  set(MMDM_PYTHON_ROOT "${Python3_ROOT_DIR}")
endif()
if(NOT MMDM_PYTHON_ROOT OR NOT IS_DIRECTORY "${MMDM_PYTHON_ROOT}")
  message(FATAL_ERROR
    "需要 MMDM_PYTHON_ROOT（Python 安装前缀，用作解释器 home）。tools/build.bat 会传，或自己 -DMMDM_PYTHON_ROOT=...")
endif()
mmdm_apply_baked_python_home(mmdm)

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

message(STATUS "embedded CPython home: ${MMDM_PYTHON_ROOT} (libs ${Python3_LIBRARIES})")
