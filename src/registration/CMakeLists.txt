add_library(mmdm_registration STATIC
  registration.cpp
)

mmdm_apply_common_settings(mmdm_registration)

target_include_directories(mmdm_registration PUBLIC "${CMAKE_SOURCE_DIR}/src")

get_property(MMDM_MODULE_LIBS GLOBAL PROPERTY MMDM_MODULE_LIBS)
#   算子实现不在产品模块表里：它由这一处显式链一次，两个宿主与三个器械都从这一条边拿到整份算子表。
target_link_libraries(mmdm_registration PUBLIC mmdm_operators mmdm_operator_implementations ${MMDM_MODULE_LIBS})

target_link_libraries(the_answer_shape_test PRIVATE mmdm_registration)

add_executable(operators_install_test "${CMAKE_SOURCE_DIR}/tests/test_142_operators_install.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_operators.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_renderers.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_image_decoder.cpp")
mmdm_apply_common_settings(operators_install_test)
target_link_libraries(operators_install_test PRIVATE mmdm_registration)

#  器械：拿产品自己的会话与算子调用口，把「一次调用前后代次差多少」自报成两行（判据是
#  tests/test_405_the_generation_says_the_call_changed.py）。它装的是产品整份算子表。它不进包，也不进任何一档的产品面。
add_executable(project_generation_test "${CMAKE_SOURCE_DIR}/tests/test_405_the_generation_says_the_call_changed.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_operators.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_renderers.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_image_decoder.cpp")
mmdm_apply_common_settings(project_generation_test)
target_link_libraries(project_generation_test PRIVATE mmdm_registration)
