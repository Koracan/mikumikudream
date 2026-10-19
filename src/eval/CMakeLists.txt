file(GLOB MMDM_EVAL_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_eval STATIC ${MMDM_EVAL_SOURCES})

mmdm_apply_common_settings(mmdm_eval)

target_include_directories(mmdm_eval PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_eval PUBLIC mmdm_core mmdm_io mmdm_physics mmdm_operators)

mmdm_register_module(eval)

add_executable(motion_sampler_key_order_test
  "${CMAKE_SOURCE_DIR}/tests/test_12_motion_sampler_key_order.cpp")
mmdm_apply_common_settings(motion_sampler_key_order_test)
target_link_libraries(motion_sampler_key_order_test PRIVATE mmdm_eval)
