# src/fixtures/：测试样机生成器 + 独立字节级校验器（票 02）。
#
# 源文件用 glob 收（CONFIGURE_DEPENDS）：新加的 .cpp 自动进库，谁都不要编辑本文件。
file(GLOB MMDM_FIXTURES_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_fixtures STATIC ${MMDM_FIXTURES_SOURCES})

mmdm_apply_common_settings(mmdm_fixtures)

target_include_directories(mmdm_fixtures PUBLIC "${CMAKE_SOURCE_DIR}/src")

# 样机生成器要用 pmx_file/vmd_file 的写侧，校验器只用自己的字节解析。
target_link_libraries(mmdm_fixtures PUBLIC mmdm_io)

# 登记给 CLI 链接（plan §2）：generate_fixtures 算子靠静态注册，需要 /WHOLEARCHIVE。
set_property(GLOBAL APPEND PROPERTY MMDM_MODULE_LIBS mmdm_fixtures)
