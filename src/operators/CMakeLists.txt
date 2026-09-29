# 算子注册表与各票的算子实现（票 01 拥有本文件的骨架；名称见 plan §5）。
add_library(mmdm_operators STATIC
  registry.cpp
  version_operator.cpp
  physics_selftest_operator.cpp
)

mmdm_apply_common_settings(mmdm_operators)

# 让其它模块能 #include "operators/registry.h"
target_include_directories(mmdm_operators PUBLIC "${CMAKE_SOURCE_DIR}/src")

# 工具版本进二进制（version 算子 / manifest 用）
target_compile_definitions(mmdm_operators PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

# 目前只有 version 算子用 Bullet；PUBLIC 让后续模块也能直接用 vendored 头文件。
# 票 06：physics_selftest 的 --profile WARN 文本住在 src/core/flag_scope.cpp（flag 适用域表的唯一实现），
# 所以本模块公开链接 mmdm_core。方向是安全的：mmdm_core 不链接任何模块（叶子），不会有环。
target_link_libraries(mmdm_operators PUBLIC bullet276 mmdm_core)

# 票 32：两条入口（execute / invoke）产出的动作**逐位相同**的 C++ 单测。
# 源文件放 tests/、目标声明放本模块（与 tests/test_12_motion_sampler_key_order.cpp 的先例同一个形状：
# 那条的声明在 src/eval/CMakeLists.txt:23-26）。放这里是因为它是**算子的两个入口**之间的判据，
# 而算子表住在 mmdm_operators；驱动是 tests/test_32_invoke_identity.py（缺二进制 = 失败，不 skip）。
# /WHOLEARCHIVE：算子靠静态初始化期注册，不整档链接的话注册表是空的（与 src/cli/CMakeLists.txt:12-16
# 同一条纪律）—— 这条 C++ 单测会以 "unknown operator: motion_set_key" 的形式红掉。
add_executable(motion_edit_invoke_identity_test "${CMAKE_SOURCE_DIR}/tests/test_32_invoke_identity.cpp")
mmdm_apply_common_settings(motion_edit_invoke_identity_test)
set(MMDM_T32_IDENTITY_LIBS mmdm_operators mmdm_eval)
target_link_libraries(motion_edit_invoke_identity_test PRIVATE ${MMDM_T32_IDENTITY_LIBS})
if(MSVC)
  foreach(lib IN LISTS MMDM_T32_IDENTITY_LIBS)
    target_link_options(motion_edit_invoke_identity_test PRIVATE "/WHOLEARCHIVE:$<TARGET_FILE:${lib}>")
  endforeach()
endif()

# 票 40 的交互入口（ik_takeover 的 invoke）**没有**自己的 C++ 单测目标：它的判据载体是自检算子
# `ik_takeover_probe`（src/eval/ik_takeover_probe_operator.cpp，与 eval_probe / physics_selftest 同一个
# 形状）—— 它自己搭起会话（栈上的 Scene + 派生出来的图）再走**真的** run_operator_invoke。
# 为什么不是像票 32 那样加一个 *_test.exe：tests/run_all.py 的 SOURCE_DIR_OWNERS 要求每个
# build/*.exe 都在那张表里登记（票 22 的目录 census），而 `ik_takeover_probe` 住在已经登记过的
# mmdm.exe 的构建图里 —— 不新增二进制、也就不必改那份登记表（它不在票 40 的边界里）。
