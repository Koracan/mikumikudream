add_library(mmdm_registration STATIC
  registration.cpp
)

mmdm_apply_common_settings(mmdm_registration)

target_include_directories(mmdm_registration PUBLIC "${CMAKE_SOURCE_DIR}/src")

get_property(MMDM_MODULE_LIBS GLOBAL PROPERTY MMDM_MODULE_LIBS)
target_link_libraries(mmdm_registration PUBLIC mmdm_operators ${MMDM_MODULE_LIBS})

target_link_libraries(motion_edit_invoke_identity_test PRIVATE mmdm_registration)
target_link_libraries(operator_answer_carries_data_test PRIVATE mmdm_registration)

add_executable(operators_install_test "${CMAKE_SOURCE_DIR}/tests/test_142_operators_install.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_operators.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_renderers.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_image_decoder.cpp")
mmdm_apply_common_settings(operators_install_test)
target_link_libraries(operators_install_test PRIVATE mmdm_registration)
