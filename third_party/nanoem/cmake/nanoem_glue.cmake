# nanoem 上游**仓库根** CMakeLists.txt 的替身（我们是 vendoring，只复制 MIT 的 nanoem/ 子目录）。
#
# 上游 vendor/nanoem/CMakeLists.txt 假定自己在仓库根被 add_subdirectory，依赖根 CMakeLists.txt 里定义的
# 这几个函数/变量。我们不复刻整份根 CMakeLists.txt —— 它会顺带 add_subdirectory(emapp/sapp/...)，
# 而 emapp 是 MPL-2.0，不进本仓库（ADR-0002 修订）。这里只补 nanoem/ 子目录真正用到的部分。
include_guard(GLOBAL)

# 上游用它的返回值构造 NANOEM_* 前缀与构建类型；nanoem/CMakeLists.txt 本身不读它们。
function(nanoem_cmake_bootstrap _project_name_prefix _build_type)
  set(${_project_name_prefix} NANOEM PARENT_SCOPE)
  set(NANOEM_LIBRARY_TYPE STATIC PARENT_SCOPE)
  string(TOLOWER "${CMAKE_BUILD_TYPE}" _nanoem_build_type_tolower)
  set(${_build_type} "${_nanoem_build_type_tolower}" PARENT_SCOPE)
endfunction()

# NANOEM_ENABLE_LTO=OFF，空操作。
function(nanoem_cmake_enable_lto target)
endfunction()

# 只被 bullet/icu/zlib 的分支调用（我们全部关掉），给个不炸的最小实现。
function(nanoem_cmake_get_install_path _name _base_path _debug_path _release_path)
  set(${_base_path} "${PROJECT_SOURCE_DIR}/dependencies/${_name}" PARENT_SCOPE)
  set(${_debug_path} "${PROJECT_SOURCE_DIR}/dependencies/${_name}/out/debug/install-root" PARENT_SCOPE)
  set(${_release_path} "${PROJECT_SOURCE_DIR}/dependencies/${_name}/out/release/install-root" PARENT_SCOPE)
endfunction()

# NANOEM_ENABLE_BULLET=OFF，不会被调用；写上以免将来开关一开就报 "unknown command"。
function(nanoem_cmake_find_glm)
  set(GLM_INCLUDE_DIR "GLM_INCLUDE_DIR-NOTFOUND" PARENT_SCOPE)
endfunction()
