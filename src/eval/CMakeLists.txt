# src/eval/：形变骨架求值（动画 → 付与/付与親 → IK → 物理 → 蒙皮）—— 票 04 拥有本目录。
#
# plan §2 的注册约定：`file(GLOB CONFIGURE_DEPENDS ...)` 收源文件 + `mmdm_register_module(eval)`，
# 新加的 .cpp 自动进库（与 core/io 一样，**不要**让别的票来编辑本文件）。
file(GLOB MMDM_EVAL_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_eval STATIC ${MMDM_EVAL_SOURCES})

mmdm_apply_common_settings(mmdm_eval)

# 求值要用场景模型（core）、PMX/VMD 读入与 JSON 转义（io）；算子靠静态初始化期注册，CLI 整档链接。
# 票 05 之后 dump_bones 在给了 --profile 时要用真的物理 stepper（physics/physics_stepper_impl.h），
# 所以再加一条 eval -> physics 的依赖（physics 只依赖 core/bullet，不反向依赖 eval，无环）。
target_include_directories(mmdm_eval PUBLIC "${CMAKE_SOURCE_DIR}/src")
target_link_libraries(mmdm_eval PUBLIC mmdm_core mmdm_io mmdm_physics)

mmdm_register_module(eval)

# 票 12 的 C++ 单测目标：**直接调 MotionSampler**（不经读侧），把打了乱序的骨轨/IK 开关轨塞给它。
# 源文件放 tests/（测试归测试），目标声明放本模块：这样不必去动票 01 的顶层 CMakeLists，
# 也不用给 tests/ 引入新的目录归属。产物落到 <build>/（顶层设的 CMAKE_RUNTIME_OUTPUT_DIRECTORY），
# 默认目标会构建它，驱动是 tests/test_12_key_order.py。
add_executable(motion_sampler_key_order_test
  "${CMAKE_SOURCE_DIR}/tests/test_12_motion_sampler_key_order.cpp")
mmdm_apply_common_settings(motion_sampler_key_order_test)
target_link_libraries(motion_sampler_key_order_test PRIVATE mmdm_eval)
