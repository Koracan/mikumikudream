# configure 阶段校验嵌入 CPython 的 pin，错了当场红并点名。
# pin 只在 tools/verify_python_pin.py 里定义；这里从它读，不另抄版本号。
include_guard(GLOBAL)

get_filename_component(MMDM_REPO_ROOT "${CMAKE_CURRENT_LIST_DIR}/.." ABSOLUTE)

# 发布构建不把构建机的绝对路径烘进 exe；MMDM_PYTHON_HOME 留空，期望 ABI 从 pin 算出。
option(MMDM_PORTABLE_BUILD
  "便携包用的 exe：不烘 MMDM_PYTHON_HOME（运行期只认 exe 旁的 python/）" OFF)

# pin 系列的 major.minor，取自校验器的 --print-pin；本文件不抄版本号。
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

# MMDM_PYTHON_ROOT 的取值顺序与 pin 校验都在这里；谁需要那份常量就调这个函数，别再 set 一遍。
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
    # 发布构建一个构建机绝对路径都不许留。
    mmdm_python_pin_abi(_mmdm_py_abi)
    if(NOT _mmdm_py_abi)
      message(FATAL_ERROR
        "便携构建（MMDM_PORTABLE_BUILD=ON）需要 pin 的 ABI，但读不出来："
        "找不到 / 跑不动 ${_mmdm_py_root}/python.exe，或它跑 tools/verify_python_pin.py --print-pin 失败。\n"
        "便携 exe 没有编译期 home，期望的 ABI 只能来自 pin —— 读不出来就没有对账的依据。")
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
      "嵌入的解释器 home 是编译期写死的，必须显式给出：\n"
      "  tools\\build.bat 会把它透传成 -DMMDM_PYTHON_ROOT=<前缀>（pin 的系列见 tools/verify_python_pin.py）。")
  endif()

  set(_mmdm_py_checker "${MMDM_REPO_ROOT}/tools/verify_python_pin.py")
  if(NOT EXISTS "${_mmdm_py_checker}")
    message(FATAL_ERROR
      "CPython pin 校验器不在：${_mmdm_py_checker}（它同时是 pin 的唯一来源）。\n"
      "MMDM_PYTHON_ROOT=${_mmdm_py_root} 已设，这里不退回「没有校验就编过去」：pin 必须可被校验。")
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
      "这是红，不是跳过：换解释器 / 改 pin 必须看得见（configure 阶段就停，不进入编译）。")
  endif()
  string(STRIP "${_mmdm_py_out}" _mmdm_py_ok)
  message(STATUS "${_mmdm_py_ok}")
endfunction()
