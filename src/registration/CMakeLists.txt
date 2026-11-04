add_library(mmdm_registration STATIC
  registration.cpp
)

mmdm_apply_common_settings(mmdm_registration)

target_include_directories(mmdm_registration PUBLIC "${CMAKE_SOURCE_DIR}/src")

get_property(MMDM_MODULE_LIBS GLOBAL PROPERTY MMDM_MODULE_LIBS)
target_link_libraries(mmdm_registration PUBLIC mmdm_operators ${MMDM_MODULE_LIBS})

target_link_libraries(operator_answer_carries_data_test PRIVATE mmdm_registration)

add_executable(operators_install_test "${CMAKE_SOURCE_DIR}/tests/test_142_operators_install.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_operators.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_renderers.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_image_decoder.cpp")
mmdm_apply_common_settings(operators_install_test)
target_link_libraries(operators_install_test PRIVATE mmdm_registration)

#  器械：驱动产品自己的会话与算子调用口，把"这一次调用交出去的那一张画面"自报成机读行（判据是
#  tests/test_385_one_picture_per_call.py）。它装的是产品整份算子表，写下的那张图落在盘上。
#  它不进包，也不进任何一档的产品面。
add_executable(one_picture_per_call_test "${CMAKE_SOURCE_DIR}/tests/test_385_one_picture_per_call.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_operators.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_renderers.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_image_decoder.cpp")
mmdm_apply_common_settings(one_picture_per_call_test)
target_link_libraries(one_picture_per_call_test PRIVATE mmdm_registration)

#  器械：拿产品自己的会话与算子调用口，把「一次调用前后代次差多少」自报成两行（判据是
#  tests/test_405_the_generation_says_the_call_changed.py）。它装的是产品整份算子表。它不进包，也不进任何一档的产品面。
add_executable(project_generation_test "${CMAKE_SOURCE_DIR}/tests/test_405_the_generation_says_the_call_changed.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_operators.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_renderers.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_image_decoder.cpp")
mmdm_apply_common_settings(project_generation_test)
target_link_libraries(project_generation_test PRIVATE mmdm_registration)
