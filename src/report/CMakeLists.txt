# src/report/：manifest 与报告（票 08 拥有本目录）。
#
# plan §2 的注册约定：自己的目录自己 add_library + mmdm_register_module，顶层 CMakeLists.txt
# 的 foreach 里已经有 report，**不要**去改顶层。
file(GLOB MMDM_REPORT_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_report STATIC ${MMDM_REPORT_SOURCES})

mmdm_apply_common_settings(mmdm_report)

# 别的模块 #include "report/manifest.h"
target_include_directories(mmdm_report PUBLIC "${CMAKE_SOURCE_DIR}/src")

# 工具名/版本/构建类型进二进制（manifest 的 tool 段必须能追到具体二进制，plan §6.1）。
# 三个值都来自顶层 CMakeLists.txt 的 project(MikuMikuDream VERSION 0.1.0)——**同源**：
# 顶层改了版本，manifest 里的 version 跟着变，不存在两处字面量。
target_compile_definitions(mmdm_report PRIVATE
  MMDM_TOOL_NAME="${PROJECT_NAME}"
  MMDM_VERSION="${PROJECT_VERSION}"
  MMDM_BUILD_KIND="${CMAKE_BUILD_TYPE}")

# manifest 的 JSON 转义复用 io 的同一份实现（json_writer.h：非法 UTF-8 -> U+FFFD，绝不吐坏字节）；
# bullet276 让 bt_bullet_version 来自**真正链接进来的** Bullet，而不是写死一个数字；
# mmdm_eval：H1 要从产物（PMX + 烘焙出来的 VMD）**重算**逐帧骨骼世界矩阵，用的就是票 04 的求值器与
# 采样器 —— 重算与产出走同一条求值路径，才不是"用另一套算法验证自己"。
target_link_libraries(mmdm_report PUBLIC mmdm_core mmdm_io mmdm_eval bullet276)

# 登记给 CLI 链接（report 算子靠静态初始化期注册，CLI 用 /WHOLEARCHIVE 整档链接）。
mmdm_register_module(report)
