file(GLOB MMDM_EVAL_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_eval STATIC ${MMDM_EVAL_SOURCES})

mmdm_apply_common_settings(mmdm_eval)

target_include_directories(mmdm_eval PUBLIC "${CMAKE_SOURCE_DIR}/src")
# 票 04：算子 API 那个叶子库（mmdm_operators）—— 这一层的日志前缀（log_line）、参数类型那几张名字、
# 算子声明那几个类型都出自它。它一条边都不指回来（它只链 mmdm_core），于是"实现库依赖算子 API"
# 在库图里是一条看得见的单向边。

target_link_libraries(mmdm_eval PUBLIC mmdm_core mmdm_io mmdm_physics mmdm_operators)

mmdm_register_module(eval)

add_executable(motion_sampler_key_order_test
  "${CMAKE_SOURCE_DIR}/tests/test_12_motion_sampler_key_order.cpp")
mmdm_apply_common_settings(motion_sampler_key_order_test)
target_link_libraries(motion_sampler_key_order_test PRIVATE mmdm_eval)
