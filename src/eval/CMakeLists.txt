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
