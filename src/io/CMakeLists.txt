# src/io/：PMX/VMD 的**文件级**模型与读写（plan §2 分层契约）。
#
# 本目录是**多票共有**：写侧（结构 → 字节）归票 02，读侧（字节 → 场景模型）归票 03；
# 两边共用这一批文件级结构体。源文件用 glob 收（CONFIGURE_DEPENDS），新加的 .cpp 自动进库
# —— 因此**谁都不要编辑本文件**。

file(GLOB MMDM_IO_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_io STATIC ${MMDM_IO_SOURCES})

mmdm_apply_common_settings(mmdm_io)

# 别的模块 #include "io/..."；本目录用 #include "core/scene.h" 与 "operators/registry.h"。
target_include_directories(mmdm_io PUBLIC "${CMAKE_SOURCE_DIR}/src")

# 登记给 CLI 链接（plan §2）。
mmdm_register_module(io)

# 自检程序（写 → 按字节读回 → 逐字段比对）：只在构建时生成，不注册算子。
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/selftest/CMakeLists.txt")
  add_subdirectory(selftest)
endif()

# vendored nanoem（MIT，读侧的解析器）靠 add_subdirectory 接入：静态构建没有 install 规则，
# 而且顶层 CMakeLists.txt 只 add_subdirectory(third_party/bullet-2.76)（票 01 拥有，票 03 不改它）。
# 它自己的 /MT、/MP 等 flag 折腾被挡在 third_party/nanoem 的目录作用域里；运行时库在那边被强制成
# MultiThreadedDLL（见 third_party/nanoem/README.md 与 ADR-0002 修订）。
add_subdirectory("${CMAKE_SOURCE_DIR}/third_party/nanoem" "${CMAKE_BINARY_DIR}/third_party/nanoem")

# 读侧要用 nanoem；场景模型在 core。算子（inspect）在最终链接时由 CLI 整档链接（/WHOLEARCHIVE）。
target_link_libraries(mmdm_io PUBLIC mmdm_core nanoem)
