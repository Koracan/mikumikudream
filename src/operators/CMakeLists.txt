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
