# 内部场景模型（票 03 拥有本文件；票 05 往本目录加 profile 类型，**不要**再改本文件的源文件收集方式）。
#
# plan §2：src/core 是多票共有目录，用 GLOB CONFIGURE_DEPENDS 收源文件，别让第二张票来编辑它。
file(GLOB MMDM_CORE_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_core STATIC ${MMDM_CORE_SOURCES})

mmdm_apply_common_settings(mmdm_core)

# 让别的模块 #include "core/scene.h"
target_include_directories(mmdm_core PUBLIC "${CMAKE_SOURCE_DIR}/src")

# 登记给 CLI 链接（plan §2）；算子靠静态初始化期注册，CLI 用 /WHOLEARCHIVE 整档链接。
mmdm_register_module(core)
