add_executable(mmdm main.cpp embedded_python.cpp api_json.cpp session_host.cpp
  embedded_python_module.cpp embedded_python_host.cpp control_port_interface.cpp
  interface_layer_operators.cpp interface_layer_renderers.cpp interface_layer_image_decoder.cpp
  offscreen_session.cpp)

mmdm_apply_common_settings(mmdm)

target_compile_definitions(mmdm PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

set(MMDM_ALL_LIBS mmdm_operators ${MMDM_MODULE_LIBS})

target_link_libraries(mmdm PRIVATE mmdm_registration ${MMDM_ALL_LIBS})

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

#  宿主那一份执行记录（result / stderr / 打断）没有一条线上的读数交给判据读，于是判据挂在这份记录上：
#  这支器械跑的是真的 CPython，读的是宿主自己填的那几格。
add_executable(python_side_cells_test
  "${CMAKE_SOURCE_DIR}/tests/test_380_the_python_side_grows_three_cells.cpp"
  embedded_python.cpp embedded_python_host.cpp embedded_python_module.cpp)
mmdm_apply_common_settings(python_side_cells_test)
target_link_libraries(python_side_cells_test PRIVATE mmdm_operators ${MMDM_MODULE_LIBS})
target_link_libraries(python_side_cells_test PRIVATE Python3::Python)
mmdm_apply_baked_python_home(python_side_cells_test)
if(WIN32)
  foreach(dll IN LISTS MMDM_PYTHON_DLLS)
    add_custom_command(TARGET python_side_cells_test POST_BUILD
      COMMAND ${CMAKE_COMMAND} -E copy_if_different "${dll}"
              "$<TARGET_FILE_DIR:python_side_cells_test>"
      COMMENT "copy ${dll} next to python_side_cells_test.exe")
  endforeach()
endif()
