# 票 01 拥有的公共构建设置。
#
# 任何 target（包括 vendored Bullet）都必须显式声明运行时库，不依赖编译器默认值：
# cl 的默认值是 /MT，而 tools/build.bat 下的其它产物用 /MD，混链会报 LNK2038。
include_guard(GLOBAL)

# 显式设置 MSVC 运行时库（/MD）。Bullet 也走这条。
function(mmdm_set_runtime_library target)
  if(MSVC)
    set_property(TARGET ${target} PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")
  endif()
endfunction()

# 我们自己的 target 的公共设置：运行时库 + UTF-8 源码。
# 源码/日志用 UTF-8 无 BOM，不加 /utf-8 时 cl 会按 GBK 解释中文常量（plan §9.4）。
function(mmdm_apply_common_settings target)
  mmdm_set_runtime_library(${target})
  if(MSVC)
    target_compile_options(${target} PRIVATE /utf-8)
  endif()
endfunction()

# 各模块目录在 add_library(mmdm_<name> ...) 之后调用，登记给 CLI 链接（plan §2）。
function(mmdm_register_module name)
  set_property(GLOBAL APPEND PROPERTY MMDM_MODULE_LIBS mmdm_${name})
endfunction()
