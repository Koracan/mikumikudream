file(GLOB MMDM_EVAL_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")
file(GLOB MMDM_EVAL_MODULES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cppm")

add_library(mmdm_eval STATIC ${MMDM_EVAL_SOURCES})

mmdm_add_modules(mmdm_eval PUBLIC ${MMDM_EVAL_MODULES})

mmdm_apply_common_settings(mmdm_eval)

target_include_directories(mmdm_eval PUBLIC "${CMAKE_SOURCE_DIR}/src")

# 蒙皮算式只有一份，在 cpu_render；这一层读它。
target_link_libraries(mmdm_eval PUBLIC mmdm_core mmdm_io mmdm_physics mmdm_cpu_render)

add_executable(motion_sampler_key_order_test
  "${CMAKE_SOURCE_DIR}/tests/modules/test_14_motion_sampler_key_order.cpp")
mmdm_apply_common_settings(motion_sampler_key_order_test)
target_link_libraries(motion_sampler_key_order_test PRIVATE mmdm_eval)
