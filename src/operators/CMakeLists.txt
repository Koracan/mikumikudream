add_library(mmdm_operators STATIC
  registry.cpp
)

mmdm_apply_common_settings(mmdm_operators)

target_include_directories(mmdm_operators PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_operators PUBLIC mmdm_core)

#   算子层是一层：实现住在这一个目标里，不按它原来住在求值层还是会话层分家。它不进产品模块表：
#   这一份由组合根显式链一次，两个宿主与三个器械都从那一处拿到整份算子表。
add_library(mmdm_operator_implementations STATIC
  camera_edit.cpp
  camera_key_edit.cpp
  collapse_controllers.cpp
  content_digest_operator.cpp
  derived_store_operator.cpp
  edit_actions.cpp
  gizmo_actions.cpp
  ik_takeover_operator.cpp
  motion_edit_operator.cpp
  operator_list.cpp
  phases_operator.cpp
  reading_operators.cpp
  row_model_operator.cpp
  session_actions.cpp
  session_decls.cpp
  session_open_operator.cpp
  session_operator_list.cpp
  session_rows.cpp
  the_readings.cpp
  world_diagnostics_operator.cpp
)

mmdm_apply_common_settings(mmdm_operator_implementations)

target_include_directories(mmdm_operator_implementations PUBLIC "${CMAKE_SOURCE_DIR}/src")

#   每一条边为什么必须在：
#   mmdm_operators 每条实现要造一份 Operator，并按名交出答案与拒绝；
#   mmdm_core 编辑数据、值、帧号与 log_line 都住内核；
#   mmdm_eval 镜头键与动作那八条要的采样、IK 与写门；
#   mmdm_session 会话那几份实现读写会话与借条（声明表与它指着的实现就在这一个目标里）；
#   mmdm_io 答案里的 JSON 文本由 io 写，镜头键那一族读的就是它。
target_link_libraries(mmdm_operator_implementations PUBLIC
  mmdm_operators
  mmdm_core
  mmdm_eval
  mmdm_session
  mmdm_io
)

add_executable(session_state_shape_test "${CMAKE_SOURCE_DIR}/tests/test_123_session_state_shape.cpp")
mmdm_apply_common_settings(session_state_shape_test)
target_link_libraries(session_state_shape_test PRIVATE mmdm_session mmdm_bake mmdm_operator_implementations)

#  器械：在算子调用口上挂临时监听者，把「这一次调用被报了几次、深度多少、判词是什么、作用域收尾说了什么」
#  与那几条探针算式真的跑过几次自报成机读行（判据是 tests/test_384_the_door_reports_every_call.py）。
#  它不进包，也不进任何一档的产品面。
add_executable(the_door_reports_every_call_test
  "${CMAKE_SOURCE_DIR}/tests/test_384_every_call_reaches_the_door.cpp")
mmdm_apply_common_settings(the_door_reports_every_call_test)
target_link_libraries(the_door_reports_every_call_test PRIVATE mmdm_operators)

get_property(MMDM_MODULE_LIBS GLOBAL PROPERTY MMDM_MODULE_LIBS)
set(MMDM_T122_LIBS mmdm_operators ${MMDM_MODULE_LIBS} mmdm_session)
add_executable(the_answer_shape_test
  "${CMAKE_SOURCE_DIR}/tests/test_122_the_answer_shape_is_one_declaration.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/embedded_python.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/embedded_python_module.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/embedded_python_host.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/api_json.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_operators.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_renderers.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_image_decoder.cpp")
mmdm_apply_common_settings(the_answer_shape_test)
target_compile_definitions(the_answer_shape_test PRIVATE MMDM_VERSION="${PROJECT_VERSION}")
target_link_libraries(the_answer_shape_test PRIVATE ${MMDM_T122_LIBS})

find_package(Python3 COMPONENTS Development REQUIRED)
target_link_libraries(the_answer_shape_test PRIVATE Python3::Python)
if(NOT MMDM_PYTHON_ROOT)
  set(MMDM_PYTHON_ROOT "${Python3_ROOT_DIR}")
endif()
if(NOT MMDM_PYTHON_ROOT OR NOT IS_DIRECTORY "${MMDM_PYTHON_ROOT}")
  message(FATAL_ERROR
    "需要 MMDM_PYTHON_ROOT（Python 安装前缀，用作解释器 home）。tools/build.bat 会传，或自己 -DMMDM_PYTHON_ROOT=...")
endif()
mmdm_apply_baked_python_home(the_answer_shape_test)
if(WIN32)
  file(GLOB MMDM_T122_PYTHON_DLLS "${MMDM_PYTHON_ROOT}/python3*.dll" "${MMDM_PYTHON_ROOT}/DLLs/python3*.dll")
  foreach(dll IN LISTS MMDM_T122_PYTHON_DLLS)
    add_custom_command(TARGET the_answer_shape_test POST_BUILD
      COMMAND ${CMAKE_COMMAND} -E copy_if_different "${dll}"
              "$<TARGET_FILE_DIR:the_answer_shape_test>"
      COMMENT "copy ${dll} next to the_answer_shape_test.exe")
  endforeach()
endif()
