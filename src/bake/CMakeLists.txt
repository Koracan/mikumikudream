file(GLOB MMDM_BAKE_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_bake STATIC ${MMDM_BAKE_SOURCES})

mmdm_apply_common_settings(mmdm_bake)

target_include_directories(mmdm_bake PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_compile_definitions(mmdm_bake PRIVATE
  MMDM_TOOL_NAME="${PROJECT_NAME}"
  MMDM_VERSION="${PROJECT_VERSION}"
  MMDM_BUILD_KIND="${CMAKE_BUILD_TYPE}")

# 票 04：算子 API 那个叶子库（mmdm_operators）—— 这一层的日志前缀（log_line）、参数类型那几张名字、
# 算子声明那几个类型都出自它。它一条边都不指回来（它只链 mmdm_core），于是"实现库依赖算子 API"
# 在库图里是一条看得见的单向边。

target_link_libraries(mmdm_bake PUBLIC mmdm_core mmdm_io mmdm_eval mmdm_physics mmdm_report
  mmdm_operators)

mmdm_register_module(bake)
