file(GLOB MMDM_EVAL_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_eval STATIC ${MMDM_EVAL_SOURCES})

mmdm_apply_common_settings(mmdm_eval)

target_include_directories(mmdm_eval PUBLIC "${CMAKE_SOURCE_DIR}/src")

#   蒙皮的算式住在渲染那一侧（cpu_render/skinning）：两个渲染器各蒙各的，而算式只有一份，于是这一层
#   也读它（导出、骨检查与帧摘要读的是同一条路）。cpu_render 自己是叶子，这条边不引回任何上层。
target_link_libraries(mmdm_eval PUBLIC mmdm_core mmdm_io mmdm_physics mmdm_operators mmdm_cpu_render)

mmdm_register_module(eval)

add_executable(motion_sampler_key_order_test
  "${CMAKE_SOURCE_DIR}/tests/test_12_motion_sampler_key_order.cpp")
mmdm_apply_common_settings(motion_sampler_key_order_test)
target_link_libraries(motion_sampler_key_order_test PRIVATE mmdm_eval)
