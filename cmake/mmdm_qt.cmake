# 没设 MMDM_QT_ROOT 就跳过 GUI；设了但校验不过必须红，不能退化成跳过。
# 版本与归档清单只在 tools/runtime/verify_qt.py 里定义，这里不重抄。
include_guard(GLOBAL)

set(MMDM_QT_ROOT "" CACHE PATH "Qt 安装根目录（来自 MMDM_QT_ROOT 环境变量或 -DMMDM_QT_ROOT=…）")
set(MMDM_QT_AVAILABLE OFF)

function(mmdm_qt_python out_var)
  mmdm_python_interpreter(_exe)
  if(NOT _exe)
    find_package(Python3 COMPONENTS Interpreter REQUIRED)
    set(_exe "${Python3_EXECUTABLE}")
  endif()
  set(${out_var} "${_exe}" PARENT_SCOPE)
endfunction()

function(mmdm_setup_qt)
  set(MMDM_QT_AVAILABLE OFF PARENT_SCOPE)

  set(_root "${MMDM_QT_ROOT}")
  if(DEFINED ENV{MMDM_QT_ROOT} AND NOT "$ENV{MMDM_QT_ROOT}" STREQUAL "")
    set(_root "$ENV{MMDM_QT_ROOT}")
  endif()

  if(_root STREQUAL "")
    message(STATUS "[INFO] 跳过 GUI：未设置 MMDM_QT_ROOT（缺的是钉死的 Qt 6.12.1 与它的 arch，见 tools/runtime/verify_qt.py）")
    return()
  endif()

  # 到这里是调用者明确要 Qt；任何一步不过都必须红。
  if(NOT IS_DIRECTORY "${_root}")
    message(FATAL_ERROR "MMDM_QT_ROOT 指向的不是一个目录：${_root}\n"
                        "这里不退回到跳过 GUI：路径写错必须当场看得见")
  endif()

  mmdm_qt_python(_mmdm_qt_py)
  set(_verify "${CMAKE_SOURCE_DIR}/tools/runtime/verify_qt.py")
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
    message(FATAL_ERROR "MMDM_QT_ROOT 没通过钉死的 Qt 校验（tools/runtime/verify_qt.py rc=${_qt_rc}）：${_root}\n"
                        "${_qt_out}${_qt_err}"
                        "这是红，不是跳过：把版本号或 --archives 集合改小了必须看得见。")
  endif()
  string(STRIP "${_qt_out}" _qt_ok)
  message(STATUS "${_qt_ok}")

  # GUI 的 Python 侧要用绑定：版本与 Qt 的 pin 不一致，窗口里就是两套 Qt 类型。
  mmdm_assert_pyside6_pin()
  add_custom_target(mmdm_qtconsole
    COMMAND "${_mmdm_qt_py}" -m tools.runtime.qtconsole_wheels "${CMAKE_RUNTIME_OUTPUT_DIRECTORY}"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
    VERBATIM)
  add_dependencies(mmdm_qtconsole mmdm_python_scripts)
  add_dependencies(mmdm_python_host mmdm_qtconsole)

  set(MMDM_QT_USE_ROOT "${_root}" PARENT_SCOPE)
  set(MMDM_QT_AVAILABLE ON PARENT_SCOPE)
endfunction()

# 在调用者的目录作用域里找 Qt：Qt 的变量要留给后面的子目录，不能锁在 mmdm_setup_qt 里。
macro(mmdm_find_qt_packages)
  list(PREPEND CMAKE_PREFIX_PATH "${MMDM_QT_USE_ROOT}")
  # 钉死的 Qt 不含 QmlCompilerPlusPrivateTools；不关掉这项可选查找，configure 每次都白搜约 0.8s。
  if(NOT DEFINED QT_NO_FIND_QMLSC)
    set(QT_NO_FIND_QMLSC TRUE)
  endif()
  # 锁定的 Windows Clang（GNU 前端、MSVC ABI）线程就是 Win32：FindThreads 的 pthread 试编只会失败，用普通变量先给结果，不写缓存。
  if(WIN32 AND CMAKE_C_COMPILER_ID STREQUAL "Clang" AND CMAKE_C_SIMULATE_ID STREQUAL "MSVC"
     AND CMAKE_C_COMPILER_FRONTEND_VARIANT STREQUAL "GNU")
    if(NOT DEFINED CMAKE_HAVE_LIBC_PTHREAD)
      set(CMAKE_HAVE_LIBC_PTHREAD "")
    endif()
    if(NOT DEFINED THREADS_HAVE_PTHREAD_ARG)
      set(THREADS_HAVE_PTHREAD_ARG FALSE)
    endif()
    if(NOT DEFINED CMAKE_HAVE_PTHREADS_CREATE)
      set(CMAKE_HAVE_PTHREADS_CREATE "")
    endif()
    if(NOT DEFINED CMAKE_HAVE_PTHREAD_CREATE)
      set(CMAKE_HAVE_PTHREAD_CREATE "")
    endif()
  endif()
  # 同一套 Windows Clang ABI 配 MSVC STL 一定有 std::atomic，不让 Qt 的 WrapAtomic 再试编一次。
  if(WIN32 AND CMAKE_CXX_COMPILER_ID STREQUAL "Clang" AND CMAKE_CXX_SIMULATE_ID STREQUAL "MSVC"
     AND CMAKE_CXX_COMPILER_FRONTEND_VARIANT STREQUAL "GNU")
    if(NOT DEFINED HAVE_STDATOMIC)
      set(HAVE_STDATOMIC 1)
    endif()
  endif()
  find_package(Qt6 REQUIRED COMPONENTS Core Gui Widgets Quick Qml QuickControls2)
  #   GUI 开着就得有 qsb：着色器在构建期烘出来，缺了不许悄悄编出没有着色器的那一版。
  find_package(Qt6 QUIET COMPONENTS ShaderTools)
  if(NOT TARGET Qt6::qsb)
    message(FATAL_ERROR "Qt ShaderTools is missing from ${MMDM_QT_USE_ROOT}: the qsb executable target Qt6::qsb is not there,"
                        " so the shaders cannot be baked. This is not permission to build a version without"
                        " shaders: fix the pinned Qt install.")
  endif()
  # Qt 的 Debug 导入库是 /MDd，本仓所有配置都是 /MD，混链报 LNK2038；映射到 Qt 的 RELEASE 变体。
  if(WIN32)
    foreach(_mmdm_qt_target Qt6::Core Qt6::Gui Qt6::Widgets Qt6::Quick Qt6::Qml Qt6::QuickControls2)
      set_property(TARGET "${_mmdm_qt_target}" PROPERTY MAP_IMPORTED_CONFIG_DEBUG RELEASE)
      set_property(TARGET "${_mmdm_qt_target}" PROPERTY MAP_IMPORTED_CONFIG_RELWITHDEBINFO RELEASE)
      set_property(TARGET "${_mmdm_qt_target}" PROPERTY MAP_IMPORTED_CONFIG_MINSIZEREL RELEASE)
    endforeach()
  endif()

  message(STATUS "[INFO] GUI 开启：mmdm_gui 链接 ${MMDM_QT_USE_ROOT}（运行前把 ${MMDM_QT_USE_ROOT}/bin 放进 PATH；"
                 "QML 模块从 ${MMDM_QT_USE_ROOT}/qml 解析，动态链接是 Qt 的 LGPLv3 要求）")
endmacro()
