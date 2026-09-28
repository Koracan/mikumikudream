# 票 02 拥有：嵌入的 CPython 的 pin 校验 —— 在 **configure 阶段**红，并且**点名**。
#
# 为什么接入点是 mmdm_common.cmake：顶层 CMakeLists.txt 由票 01 拥有，本票不改它；而顶层在
# project() 之后 `include(mmdm_common)`（第 8-9 行），那就是既有的、唯一的公共构建缝。
# 于是「换一台机器 / 换一个 Python / 把 pin 改坏」都在 **configure** 阶段失败，而不是留到
# 链接期（找不到 python314.lib）或运行期（import 不到标准库、sys.prefix 指错）。
#
# **pin 的唯一来源**是 tools/verify_python_pin.py 的 PIN_VERSION —— 本文件刻意不抄一份版本号：
# 抄一份就多一个会漂的副本，而且「把 pin 改错必须红」这条反证会变成"要改两处才红"。
#
# 校验对象 = **会被 src/cli 编译期写进 MMDM_PYTHON_HOME 的那个前缀**（同源，不是另找一个 python）：
#   MMDM_PYTHON_ROOT（tools/build.bat 传的 -D）> 环境变量 MMDM_PYTHON_ROOT > Python3_ROOT_DIR。
#   src/cli/CMakeLists.txt 的取值顺序正是「MMDM_PYTHON_ROOT 优先，否则 Python3_ROOT_DIR」，
#   所以这里校验的确实是会被烘进二进制的那条 home。
#
# 三条纪律（与 tools/verify_python_pin.py、tools/build.bat、tools/test.bat 共用同一份判据）：
#   1) 校验器不在 -> FATAL_ERROR（宁可红，也不许"没有校验就这么编过去"）；
#   2) 解释器跑不起来 / 版本不符 -> FATAL_ERROR，消息里带**找到的版本**、**pin 的期望版本**、
#      **从哪个路径来的**（由校验器打印，本文件原样带出）；
#   3) 通过 -> 打一行 [INFO]，把 pin 与它来自哪个路径记进 configure 日志。
include_guard(GLOBAL)

# 本文件所在目录的父目录 = 仓库根（configure 模式与 `cmake -P` 脚本模式都成立）。
get_filename_component(MMDM_REPO_ROOT "${CMAKE_CURRENT_LIST_DIR}/.." ABSOLUTE)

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
      "  tools\\build.bat 会把它透传成 -DMMDM_PYTHON_ROOT=<前缀>（pin 的版本见 tools/verify_python_pin.py）。")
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
