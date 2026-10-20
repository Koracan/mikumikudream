add_library(mmdm_operators STATIC
  registry.cpp
)

mmdm_apply_common_settings(mmdm_operators)

target_include_directories(mmdm_operators PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_operators PUBLIC mmdm_core)

add_executable(session_state_shape_test "${CMAKE_SOURCE_DIR}/tests/test_123_session_state_shape.cpp")
mmdm_apply_common_settings(session_state_shape_test)
target_link_libraries(session_state_shape_test PRIVATE mmdm_session)

add_executable(motion_edit_invoke_identity_test "${CMAKE_SOURCE_DIR}/tests/test_32_invoke_identity.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_operators.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_renderers.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_image_decoder.cpp")
mmdm_apply_common_settings(motion_edit_invoke_identity_test)
target_link_libraries(motion_edit_invoke_identity_test PRIVATE mmdm_operators mmdm_eval mmdm_session)

get_property(MMDM_MODULE_LIBS GLOBAL PROPERTY MMDM_MODULE_LIBS)
set(MMDM_T122_LIBS mmdm_operators ${MMDM_MODULE_LIBS} mmdm_session)
add_executable(operator_answer_carries_data_test
  "${CMAKE_SOURCE_DIR}/tests/test_122_operator_answer_carries_data.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/embedded_python.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/embedded_python_module.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/embedded_python_host.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/api_json.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/control_port_interface.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_operators.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_renderers.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_image_decoder.cpp")
mmdm_apply_common_settings(operator_answer_carries_data_test)
target_compile_definitions(operator_answer_carries_data_test PRIVATE MMDM_VERSION="${PROJECT_VERSION}")
target_link_libraries(operator_answer_carries_data_test PRIVATE ${MMDM_T122_LIBS})

find_package(Python3 COMPONENTS Development REQUIRED)
target_link_libraries(operator_answer_carries_data_test PRIVATE Python3::Python)
if(NOT MMDM_PYTHON_ROOT)
  set(MMDM_PYTHON_ROOT "${Python3_ROOT_DIR}")
endif()
if(NOT MMDM_PYTHON_ROOT OR NOT IS_DIRECTORY "${MMDM_PYTHON_ROOT}")
  message(FATAL_ERROR
    "需要 MMDM_PYTHON_ROOT（Python 安装前缀，用作解释器 home）。tools/build.bat 会传，或自己 -DMMDM_PYTHON_ROOT=...")
endif()
mmdm_apply_baked_python_home(operator_answer_carries_data_test)
if(WIN32)
  file(GLOB MMDM_T122_PYTHON_DLLS "${MMDM_PYTHON_ROOT}/python3*.dll" "${MMDM_PYTHON_ROOT}/DLLs/python3*.dll")
  foreach(dll IN LISTS MMDM_T122_PYTHON_DLLS)
    add_custom_command(TARGET operator_answer_carries_data_test POST_BUILD
      COMMAND ${CMAKE_COMMAND} -E copy_if_different "${dll}"
              "$<TARGET_FILE_DIR:operator_answer_carries_data_test>"
      COMMENT "copy ${dll} next to operator_answer_carries_data_test.exe")
  endforeach()
endif()
