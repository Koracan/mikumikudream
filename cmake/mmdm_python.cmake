# 票 02 拥有：嵌入的 CPython 的 pin 校验 —— 在 **configure 阶段**红，并且**点名**。
#
# 为什么接入点是 mmdm_common.cmake：顶层 CMakeLists.txt 由票 01 拥有，本票不改它；而顶层在
# project() 之后 `include(mmdm_common)`（第 8-9 行），那就是既有的、唯一的公共构建缝。
# 于是「换一台机器 / 换一个 Python / 把 pin 改坏」都在 **configure** 阶段失败，而不是留到
# 链接期（找不到 python314.lib）或运行期（import 不到标准库、sys.prefix 指错）。
#
# **pin 的唯一来源**是 tools/verify_python_pin.py 的 PIN_SERIES —— 本文件刻意不抄一份版本号：
# 抄一份就多一个会漂的副本，而且「把 pin 改错必须红」这条反证会变成"要改两处才红"。
#
# 校验对象 = **会被 src/cli 编译期写进 MMDM_PYTHON_HOME 的那个前缀**（同源，不是另找一个 python）：
#   MMDM_PYTHON_ROOT（tools/build.bat 传的 -D）> 环境变量 MMDM_PYTHON_ROOT > Python3_ROOT_DIR。
#   src/cli/CMakeLists.txt 的取值顺序正是「MMDM_PYTHON_ROOT 优先，否则 Python3_ROOT_DIR」，
#   所以这里校验的确实是会被烘进二进制的那条 home。
#
# 三条纪律（与 tools/verify_python_pin.py、tools/build.bat、tools/test.bat 共用同一份判据）：
#   1) 校验器不在 -> FATAL_ERROR（宁可红，也不许"没有校验就这么编过去"）；
#   2) 解释器跑不起来 / **系列**不符 -> FATAL_ERROR，消息里带**找到的完整版本**（事实）、
#      **pin 的期望系列**（判据）、**从哪个路径来的**（由校验器打印，本文件原样带出）；
#   3) 通过 -> 打一行 [INFO]，把 pin 与它来自哪个路径记进 configure 日志。
include_guard(GLOBAL)

# 本文件所在目录的父目录 = 仓库根（configure 模式与 `cmake -P` 脚本模式都成立）。
get_filename_component(MMDM_REPO_ROOT "${CMAKE_CURRENT_LIST_DIR}/.." ABSOLUTE)


# 票 06（便携打包）：**发布构建不许把构建机的绝对路径烘进 exe**。
#
# 用户故事 13 要的是一条**会红的断言**（「包里没有构建机绝对路径」），而票 01 把编译期那条 home
# 降级成了**回退**（开发机上仍要能用）。两件事靠这一条开关分开：
#   * OFF（默认，开发构建）：照旧烘 MMDM_PYTHON_HOME=<MMDM_PYTHON_ROOT>（绝对路径，回退用）；
#   * ON（便携/发布构建）：MMDM_PYTHON_HOME 烘成**空串**（回退等于没有），而「exe 期望哪一套
#     ABI」改从 **pin** 算出来烘成 MMDM_PYTHON_ABI（= pin 系列的 major.minor）。
# 为什么 ABI 也必须有来源：runtime_home.cpp 的期望值原来是「从编译期那条 home 里那些
# python3XX.* 的名字读出来的」—— 便携构建里那条 home 是空的，于是期望值会**消失**，
# 「包里那份运行时对不对得上」这条对账也就没了。ABI 取自 tools/verify_python_pin.py（pin 的
# 唯一来源），仍然是**外部事实**，不是实现自己造的期望值。
option(MMDM_PORTABLE_BUILD
  "便携包用的 exe：不烘 MMDM_PYTHON_HOME（运行期只认 exe 旁的 python/）" OFF)


# pin 的 ABI（= pin 系列的 major.minor）。来源只有一处：tools/verify_python_pin.py 的 PIN_SERIES，
# 用它的 --print-pin 读出来（本文件**不抄**版本号 —— 抄一份就多一个会漂的副本）。
function(mmdm_python_pin_abi out_var)
  mmdm_python_pin_root(_root)
  if(NOT _root)
    set(_root "${Python3_ROOT_DIR}")
  endif()
  set(_abi "")
  if(_root AND EXISTS "${_root}/python.exe")
    execute_process(
      COMMAND "${_root}/python.exe" "${MMDM_REPO_ROOT}/tools/verify_python_pin.py" --print-pin
      WORKING_DIRECTORY "${MMDM_REPO_ROOT}"
      RESULT_VARIABLE _rc
      OUTPUT_VARIABLE _pin
      ERROR_QUIET
      OUTPUT_STRIP_TRAILING_WHITESPACE)
    if(_rc STREQUAL "0" AND _pin MATCHES "^([0-9]+)\\.([0-9]+)")
      set(_abi "${CMAKE_MATCH_1}.${CMAKE_MATCH_2}")
    endif()
  endif()
  set(${out_var} "${_abi}" PARENT_SCOPE)
endfunction()


# 票 01：把「编译期的家目录」给某个 target（mmdm_runtime 是它的消费者，mmdm / mmdm_gui 也用它
# 做回退路径）。**放在这里**的理由：MMDM_PYTHON_ROOT 的取值顺序与 pin 校验都在本文件，
# 值只有一处来源 —— 谁需要那份常量就调这个函数，不许在别处再 set 一遍 MMDM_PYTHON_ROOT。
# 用法：本文件在 configure 阶段（顶层 include(mmdm_common)）已经跑过 mmdm_assert_python_pin()，
# 所以本函数只做「取值 + 上定义」，不重复校验。
function(mmdm_apply_baked_python_home target)
  if(NOT TARGET ${target})
    message(FATAL_ERROR "mmdm_apply_baked_python_home(${target})：这个 target 不存在")
  endif()
  mmdm_python_pin_root(_mmdm_py_root)
  if(NOT _mmdm_py_root)
    set(_mmdm_py_root "${Python3_ROOT_DIR}")
  endif()
  if(NOT _mmdm_py_root OR NOT IS_DIRECTORY "${_mmdm_py_root}")
    message(FATAL_ERROR
      "需要 MMDM_PYTHON_ROOT（CPython 前缀，用作编译期写死的解释器 home）："
      "tools\\build.bat 会传 -DMMDM_PYTHON_ROOT=<前缀>。")
  endif()
  file(TO_CMAKE_PATH "${_mmdm_py_root}" _mmdm_py_root)
  if(MMDM_PORTABLE_BUILD)
    # ★ 发布构建：一个构建机的绝对路径都不许留 ★ 见文件头 option() 上面那一段。
    mmdm_python_pin_abi(_mmdm_py_abi)
    if(NOT _mmdm_py_abi)
      message(FATAL_ERROR
        "便携构建（MMDM_PORTABLE_BUILD=ON）需要 pin 的 ABI，但读不出来："
        "找不到 / 跑不动 ${_mmdm_py_root}/python.exe，或它跑 tools/verify_python_pin.py --print-pin 失败。\n"
        "ABI 不是可有可无的：便携 exe 没有编译期 home，期望的 ABI 只能来自 pin ——"
        "读不出来就等于「包里那份运行时对不对得上」没有判据。")
    endif()
    target_compile_definitions(${target} PRIVATE
      MMDM_PYTHON_HOME=""
      MMDM_PYTHON_ABI="${_mmdm_py_abi}")
    message(STATUS "[INFO] portable build: ${target} 不烘 MMDM_PYTHON_HOME（期望 ABI=${_mmdm_py_abi}，来自 pin）")
  else()
    target_compile_definitions(${target} PRIVATE MMDM_PYTHON_HOME="${_mmdm_py_root}")
  endif()
endfunction()


function(mmdm_python_pin_root out_var)
  set(_root "")
  if(MMDM_PYTHON_ROOT)
    set(_root "${MMDM_PYTHON_ROOT}")
  elseif(DEFINED ENV{MMDM_PYTHON_ROOT} AND NOT "$ENV{MMDM_PYTHON_ROOT}" STREQUAL "")
    set(_root "$ENV{MMDM_PYTHON_ROOT}")
  elseif(Python3_ROOT_DIR)
    set(_root "${Python3_ROOT_DIR}")
  endif()
  set(${out_var} "${_root}" PARENT_SCOPE)
endfunction()

function(mmdm_assert_python_pin)
  if(NOT WIN32)
    message(STATUS "[INFO] 非 Windows：跳过嵌入 CPython 的 pin 校验（本仓库的构建与打包只在 Windows + MSVC 上）")
    return()
  endif()

  mmdm_python_pin_root(_mmdm_py_root)
  if(_mmdm_py_root STREQUAL "")
    message(FATAL_ERROR
      "找不到要校验的 CPython 前缀：MMDM_PYTHON_ROOT 与 Python3_ROOT_DIR 都没设。\n"
      "嵌入的解释器 home 是编译期写死的，过去它默认到某台机器的绝对路径而不检查；现在必须显式给出：\n"
      "  tools\\build.bat 会把它透传成 -DMMDM_PYTHON_ROOT=<前缀>（pin 的系列见 tools/verify_python_pin.py）。")
  endif()

  set(_mmdm_py_checker "${MMDM_REPO_ROOT}/tools/verify_python_pin.py")
  if(NOT EXISTS "${_mmdm_py_checker}")
    message(FATAL_ERROR
      "CPython pin 校验器不在：${_mmdm_py_checker}（它同时是 pin 的唯一来源）。\n"
      "MMDM_PYTHON_ROOT=${_mmdm_py_root} 已设，这里**不**退回「没有校验就编过去」：pin 必须可被校验。")
  endif()

  execute_process(
    COMMAND "${_mmdm_py_root}/python.exe" "${_mmdm_py_checker}" --root "${_mmdm_py_root}"
    WORKING_DIRECTORY "${MMDM_REPO_ROOT}"
    RESULT_VARIABLE _mmdm_py_rc
    OUTPUT_VARIABLE _mmdm_py_out
    ERROR_VARIABLE _mmdm_py_err)
  if(NOT _mmdm_py_rc STREQUAL "0")
    message(FATAL_ERROR
      "嵌入的 CPython 没通过 pin 校验（tools/verify_python_pin.py rc=${_mmdm_py_rc}）："
      "MMDM_PYTHON_ROOT=${_mmdm_py_root}\n"
      "${_mmdm_py_out}${_mmdm_py_err}"
      "这是**红**，不是跳过：换解释器 / 改 pin 必须看得见（configure 阶段就停，不进入编译）。")
  endif()
  string(STRIP "${_mmdm_py_out}" _mmdm_py_ok)
  message(STATUS "${_mmdm_py_ok}")
endfunction()
