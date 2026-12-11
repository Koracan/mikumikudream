include_guard(GLOBAL)

# 每个 target 都显式声明 /MD，不依赖 cl 默认的 /MT；混链报 LNK2038。
function(mmdm_set_runtime_library target)
  if(MSVC)
    set_property(TARGET ${target} PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")
  endif()
endfunction()

# MSVC 链接器把构建时刻写进 PE 头；/Brepro 让同一批目标文件重链仍逐字节相同。
# 静态库与 UTILITY 没有链接步，不加。
function(mmdm_apply_deterministic_link target)
  if(NOT MSVC)
    return()
  endif()
  get_target_property(_mmdm_kind ${target} TYPE)
  if(NOT _mmdm_kind)
    message(FATAL_ERROR "mmdm_apply_deterministic_link(${target})：这个 target 不存在")
  endif()
  if(_mmdm_kind STREQUAL "STATIC_LIBRARY" OR _mmdm_kind STREQUAL "UTILITY")
    return()
  endif()
  target_link_options(${target} PRIVATE /Brepro)
endfunction()

# 自己 target 的公共设置：运行时库、可复现链接、UTF-8 源码。
# cl 默认按 GBK 解释源码里的中文常量，所以加 /utf-8。
function(mmdm_apply_common_settings target)
  mmdm_set_runtime_library(${target})
  mmdm_apply_deterministic_link(${target})
  if(MSVC)
    target_compile_options(${target} PRIVATE /utf-8)
  endif()
  # 进程的活动代码页由清单定成 UTF-8：命令行、argv 与内嵌解释器的 sys.argv 都按它解码，机器上原本是哪一页都不改变
  # 到达的字节。Linux 没有清单这一件，故只在 WIN32 下映进链接输入。
  if(WIN32 AND MSVC)
    get_target_property(_mmdm_kind ${target} TYPE)
    if(_mmdm_kind STREQUAL "EXECUTABLE")
      set(_mmdm_utf8_manifest "${CMAKE_SOURCE_DIR}/cmake/windows-utf8.manifest")
      target_link_options(${target} PRIVATE
        "/MANIFEST:EMBED"
        "/MANIFESTINPUT:${_mmdm_utf8_manifest}")
      set_property(TARGET ${target} APPEND PROPERTY LINK_DEPENDS "${_mmdm_utf8_manifest}")
    endif()
  endif()
  # clang 与 gcc 默认把 a*b+c 合成 FMA，与 cl 的 /fp:precise 算出不同字节；-Xclang 是 clang-cl 接受的形式。
  if(CMAKE_CXX_COMPILER_ID MATCHES "Clang")
    target_compile_options(${target} PRIVATE -Xclang -ffp-contract=off)
  elseif(CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
    target_compile_options(${target} PRIVATE -ffp-contract=off)
  endif()
  # 一个闭集加一个取值，没答的 switch 必须编不过，而不能只是一句警告：闭集靠编译器守着，不靠记得改。
  if(CMAKE_CXX_COMPILER_ID MATCHES "Clang" OR CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
    target_compile_options(${target} PRIVATE -Werror=switch)
  elseif(MSVC)
    target_compile_options(${target} PRIVATE /we4062)
  endif()
endfunction()

# /MD（MultiThreadedDLL）是 Qt 与 CPython 官方二进制用的 CRT；其它值在链接期报 LNK2038，configure 阶段就拦。
function(mmdm_assert_md_runtime_library)
  if(NOT MSVC)
    return()
  endif()
  if(NOT CMAKE_MSVC_RUNTIME_LIBRARY STREQUAL "MultiThreadedDLL")
    set(_mmdm_bad_runtime "${CMAKE_MSVC_RUNTIME_LIBRARY}")
    message(FATAL_ERROR "运行时库必须是 MultiThreadedDLL（/MD），现在是 '${_mmdm_bad_runtime}'：Qt 6 与嵌入的 CPython 都是 /MD，改成 /MT 或 /MDd 会在链接期报 LNK2038（或运行期混 CRT）。")
  endif()
endfunction()

include(mmdm_python)
mmdm_assert_python_pin()

# 便携包里的入口只能靠 $ORIGIN 找到自己那几个库（包内布局：lib/ 与 python/lib/）。
# 构建树里 CMake 默认把每个被链接的库目录写进 RPATH —— 那是**构建机的绝对路径**，而发布包一个
# 都不许有（判据 check_no_machine_paths 读的就是那串字节）。所以便携构建换成包里那一份 RPATH，
# 构建树里跑它要给 LD_LIBRARY_PATH（mise run pack 自己会做，见 tools/portable/pack_portable.run_library_dirs）。
if(MMDM_PORTABLE_BUILD AND NOT WIN32)
  set(CMAKE_BUILD_WITH_INSTALL_RPATH ON)
  set(CMAKE_INSTALL_RPATH "$ORIGIN:$ORIGIN/lib:$ORIGIN/python/lib")
  message(STATUS "[INFO] portable build: the RPATH is the package layout ($ORIGIN:$ORIGIN/lib:$ORIGIN/python/lib)")
endif()

# 发布包把库放在 exe 旁边的目录里（lib/、python/），而加载器只在 exe 旁边找。清单里声明对这几个私有程序集
# 的依赖，加载器就改去同名目录里解析那批文件名；目录里那份 <目录>.manifest 由打包器生成，exe 这边只认名字。
# 依赖那一侧的 processorArchitecture 故意不写：实测两侧都写就必须一模一样、只写一侧则 14001，而两侧都不写
# 照样匹配 —— 那样打包器就不必复制架构这个事实。
# 只在便携构建挂：构建树里没有那些目录，而声明了依赖却找不到目录时，exe 在启动那一刻就红（实测 14001），
# 所以便携构建的 exe 只在打好的包里成立。
function(mmdm_attach_package_dependencies target)
  if(NOT (WIN32 AND MSVC AND MMDM_PORTABLE_BUILD))
    return()
  endif()
  get_target_property(_mmdm_kind ${target} TYPE)
  if(NOT _mmdm_kind STREQUAL "EXECUTABLE")
    message(FATAL_ERROR "mmdm_attach_package_dependencies(${target})：清单只挂在可执行文件上")
  endif()
  if(CMAKE_SYSTEM_PROCESSOR MATCHES "^(AMD64|amd64|x86_64)$")
    set(_mmdm_arch "amd64")
  elseif(CMAKE_SYSTEM_PROCESSOR MATCHES "^(ARM64|arm64|aarch64)$")
    set(_mmdm_arch "arm64")
  elseif(CMAKE_SYSTEM_PROCESSOR MATCHES "^(x86|X86|i[3-6]86)$")
    set(_mmdm_arch "x86")
  else()
    message(FATAL_ERROR "mmdm_attach_package_dependencies(${target})：不认识的处理器架构 '${CMAKE_SYSTEM_PROCESSOR}'，"
                        "程序集清单的 processorArchitecture 只能是 amd64 / arm64 / x86")
  endif()
  set(_mmdm_dependencies "")
  foreach(_mmdm_dir IN LISTS ARGN)
    string(APPEND _mmdm_dependencies
      "  <dependency><dependentAssembly><assemblyIdentity type=\"win32\" name=\"${_mmdm_dir}\" version=\"1.0.0.0\"/></dependentAssembly></dependency>\n")
  endforeach()
  set(MMDM_MANIFEST_NAME "${target}")
  set(MMDM_MANIFEST_VERSION "${PROJECT_VERSION}.${MMDM_VERSION_TWEAK}")
  set(MMDM_MANIFEST_ARCH "${_mmdm_arch}")
  set(MMDM_MANIFEST_DEPENDENCIES "${_mmdm_dependencies}")
  set(_mmdm_manifest "${MMDM_GENERATED_DIR}/${target}_package.manifest")
  configure_file("${CMAKE_CURRENT_FUNCTION_LIST_DIR}/mmdm_package_dependencies.manifest.in" "${_mmdm_manifest}" @ONLY)
  target_link_options(${target} PRIVATE "/MANIFESTINPUT:${_mmdm_manifest}")
  set_property(TARGET ${target} APPEND PROPERTY LINK_DEPENDS "${_mmdm_manifest}")
endfunction()
