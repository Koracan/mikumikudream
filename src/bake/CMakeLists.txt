# src/bake/：塌陷为纯 FK + 写出 VMD（票 06 拥有本目录）。
#
# plan §2 的注册约定：file(GLOB CONFIGURE_DEPENDS ...) 收源文件 + mmdm_register_module(bake)，
# 新加的 .cpp 自动进库（**不要**让别的票编辑本文件）。
file(GLOB MMDM_BAKE_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_bake STATIC ${MMDM_BAKE_SOURCES})

mmdm_apply_common_settings(mmdm_bake)

# 别的模块 #include "bake/..."（本模块目前没有公开头，保留同一条约定）
target_include_directories(mmdm_bake PUBLIC "${CMAKE_SOURCE_DIR}/src")

# 工具名/版本/构建类型进二进制：manifest 的 tool 段必须能追到具体二进制（plan §6.1）。
# 三个值都来自顶层 CMakeLists.txt 的 project(MikuMikuDream VERSION 0.1.0) —— 与 src/report 同源，
# 顶层改了版本，这里跟着变（不存在第二处字面量）。
target_compile_definitions(mmdm_bake PRIVATE
  MMDM_TOOL_NAME="${PROJECT_NAME}"
  MMDM_VERSION="${PROJECT_VERSION}"
  MMDM_BUILD_KIND="${CMAKE_BUILD_TYPE}")

# 算子在静态初始化期注册，CLI 用 /WHOLEARCHIVE 整档链接。
# 依赖：core（场景/接口）、io（PMX/VMD 读写）、eval（求值）、physics（Bullet 步进器）、report（manifest）。
# bullet276 由 mmdm_physics 的 PUBLIC 依赖传递过来（BT_BULLET_VERSION 要取真链接进来的那个值）。
target_link_libraries(mmdm_bake PUBLIC mmdm_core mmdm_io mmdm_eval mmdm_physics mmdm_report)

mmdm_register_module(bake)
