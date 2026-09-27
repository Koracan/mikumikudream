# src/io/：PMX/VMD 的**文件级**模型与读写（plan §2 分层契约）。
#
# 写侧（票 02）与读侧（票 03）共用这一批文件级结构体；源文件用 glob 收（CONFIGURE_DEPENDS），
# 新加的 .cpp 自动进库 —— 因此**谁都不要编辑本文件**。
file(GLOB MMDM_IO_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_io STATIC ${MMDM_IO_SOURCES})

mmdm_apply_common_settings(mmdm_io)

# 让其它模块能 #include "io/vmd_file.h"
target_include_directories(mmdm_io PUBLIC "${CMAKE_SOURCE_DIR}/src")

# 登记给 CLI 链接（plan §2）。
set_property(GLOBAL APPEND PROPERTY MMDM_MODULE_LIBS mmdm_io)

# 自检程序（写 → 按字节读回 → 逐字段比对）：只在构建时生成，不注册算子。
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/selftest/CMakeLists.txt")
  add_subdirectory(selftest)
endif()
