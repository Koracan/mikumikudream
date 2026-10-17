file(GLOB MMDM_RUNTIME_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_runtime STATIC ${MMDM_RUNTIME_SOURCES})

mmdm_apply_common_settings(mmdm_runtime)

target_include_directories(mmdm_runtime PUBLIC "${CMAKE_SOURCE_DIR}/src")
# 票 04：算子 API 那个叶子库（mmdm_operators）—— 这一层的日志前缀（log_line）、参数类型那几张名字、
# 算子声明那几个类型都出自它。它一条边都不指回来（它只链 mmdm_core），于是"实现库依赖算子 API"
# 在库图里是一条看得见的单向边。

target_link_libraries(mmdm_runtime PUBLIC mmdm_core mmdm_operators bullet276)

# version 算子报的那一份版本就是这个（与 --version / manifest / 关于框同一个 MMDM_VERSION）。
target_compile_definitions(mmdm_runtime PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

mmdm_register_module(runtime)

mmdm_apply_baked_python_home(mmdm_runtime)