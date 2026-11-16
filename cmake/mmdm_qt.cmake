# 票 12 拥有：把钉死的 Qt 接进构建（获取那一半在 tools/fetch_qt.bat）。
#
# 三条纪律，每条都有一条能失败的路：
#
#   1) **没设 MMDM_QT_ROOT ⇒ GUI 整体跳过（default OFF）**，并打印一行 [INFO] 说明为什么跳过。
#      没有 Qt 的机器上 `tools\test.bat` 必须照样全绿，所以这里是「默认关」而不是「默认红」。
#   2) **设了、但没通过 tools/verify_qt.py 的钉死校验 ⇒ FATAL_ERROR，绝不退回「跳过」**。
#      否则「版本号 / --archives 集合被篡改」与「这台机器没装 Qt」在构建结果上长得一模一样，
#      票面要求的反证（篡改必须红）就永远跑不出来。
#   3) 决策只看**环境变量**。tools/build.bat 每次都会把它透传成 `-DMMDM_QT_ROOT=...`（未设时是空串），
#      所以 CMakeCache 里的旧值会被这一次的命令行显式覆盖 —— 不会出现「上一次构建带 Qt、
#      这一次忘了带，却仍然编出 GUI」这种假象。
#
# 版本号/arch/archives 的**唯一权威是 tools/verify_qt.py**（它又和 fetch_qt.bat 的安装配方互为
# 独立来源）。本文件刻意**不再抄一份版本号**：find_package 不写版本，因为盘上那份 Qt 是不是钉死的
# 6.11.2 由校验脚本回答；在这里再写一遍只会多一个会漂的副本。
include_guard(GLOBAL)

set(MMDM_QT_ROOT "" CACHE PATH "Qt 安装根目录（来自 MMDM_QT_ROOT 环境变量或 -DMMDM_QT_ROOT=…）")
set(MMDM_QT_AVAILABLE OFF)

# 选解释器：用仓库自己的纪律（plan §4 —— PATH 上的 python 是坏的 mise shim）。
function(mmdm_qt_python out_var)
  if(DEFINED MMDM_PYTHON_ROOT AND EXISTS "${MMDM_PYTHON_ROOT}/python.exe")
    set(${out_var} "${MMDM_PYTHON_ROOT}/python.exe" PARENT_SCOPE)
  elseif(DEFINED ENV{MMDM_PYTHON_ROOT} AND EXISTS "$ENV{MMDM_PYTHON_ROOT}/python.exe")
    set(${out_var} "$ENV{MMDM_PYTHON_ROOT}/python.exe" PARENT_SCOPE)
  else()
    find_package(Python3 COMPONENTS Interpreter REQUIRED)
    set(${out_var} "${Python3_EXECUTABLE}" PARENT_SCOPE)
  endif()
endfunction()

function(mmdm_setup_qt)
  set(MMDM_QT_AVAILABLE OFF PARENT_SCOPE)

  set(_root "${MMDM_QT_ROOT}")
  if(DEFINED ENV{MMDM_QT_ROOT} AND NOT "$ENV{MMDM_QT_ROOT}" STREQUAL "")
    set(_root "$ENV{MMDM_QT_ROOT}")
  endif()

  if(_root STREQUAL "")
    message(STATUS "[INFO] 跳过 GUI：未设置 MMDM_QT_ROOT（缺钉死的 Qt 6.11.2 win64_msvc2022_64；"
                   "装法见 docs/build/qt-gui.md）")
    return()
  endif()

  # 从这里往下 = 调用者明确要 Qt。任何一步不通过都必须 FATAL_ERROR，不许退化成「跳过」。
  if(NOT MSVC)
    message(FATAL_ERROR "MMDM_QT_ROOT=${_root} 要求 MSVC：钉死的 Qt 是 win64_msvc2022_64。"
                        "非 MSVC 平台上本仓库没有 Qt 配方，请**不要**设 MMDM_QT_ROOT。")
  endif()
  if(NOT IS_DIRECTORY "${_root}")
    message(FATAL_ERROR "MMDM_QT_ROOT 指向的不是一个目录：${_root}\n"
                        "（这里**不**退回「跳过 GUI」：路径写错必须当场看得见）")
  endif()

  mmdm_qt_python(_mmdm_qt_py)
  set(_verify "${CMAKE_SOURCE_DIR}/tools/verify_qt.py")
  if(NOT EXISTS "${_verify}")
    message(FATAL_ERROR "校验脚本不在：${_verify}（MMDM_QT_ROOT 已设，拒绝在没有校验的情况下接上 Qt）")
  endif()

  execute_process(
    COMMAND "${_mmdm_qt_py}" "${_verify}" --root "${_root}"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
    RESULT_VARIABLE _qt_rc
    OUTPUT_VARIABLE _qt_out
    ERROR_VARIABLE _qt_err)
  if(NOT _qt_rc STREQUAL "0")
    message(FATAL_ERROR "MMDM_QT_ROOT 没通过钉死的 Qt 校验（tools/verify_qt.py rc=${_qt_rc}）：${_root}\n"
                        "${_qt_out}${_qt_err}"
                        "这是**红**，不是跳过：把版本号或 --archives 集合改小了必须看得见。")
  endif()
  string(STRIP "${_qt_out}" _qt_ok)
  message(STATUS "${_qt_ok}")

  list(PREPEND CMAKE_PREFIX_PATH "${_root}")
  find_package(Qt6 REQUIRED COMPONENTS Core Gui Widgets Quick Qml QuickControls2)
  # Qt 的 Debug 导入库（Qt6Cored.lib）是 /MDd，而我们**所有**配置都是 /MD（见 mmdm_common.cmake）：
  # 混链会报 LNK2038。所以把「我们的 Debug / RelWithDebInfo / MinSizeRel」映射到 Qt 的 RELEASE 变体，
  # 于是 -DCMAKE_BUILD_TYPE=Debug 也能链上同一份 Release Qt（Debug 只是我们自己的代码不带优化）。
  # 这是「Debug 配置同样成立」的可执行版本；验收里真的跑了一次 Debug 的 mmdm_gui 构建。
  foreach(_mmdm_qt_target Qt6::Core Qt6::Gui Qt6::Widgets Qt6::Quick Qt6::Qml Qt6::QuickControls2)
    set_property(TARGET "${_mmdm_qt_target}" PROPERTY MAP_IMPORTED_CONFIG_DEBUG RELEASE)
    set_property(TARGET "${_mmdm_qt_target}" PROPERTY MAP_IMPORTED_CONFIG_RELWITHDEBINFO RELEASE)
    set_property(TARGET "${_mmdm_qt_target}" PROPERTY MAP_IMPORTED_CONFIG_MINSIZEREL RELEASE)
  endforeach()

  message(STATUS "[INFO] GUI 开启：mmdm_gui 与 mmdm_gui_next 链接 ${_root}（运行前把 ${_root}/bin 放进 PATH；"
                 "用 qtbase 与 qtdeclarative，QML 模块从 ${_root}/qml 解析，动态链接是 Qt 的 LGPLv3 要求）")
  set(MMDM_QT_AVAILABLE ON PARENT_SCOPE)
endfunction()
