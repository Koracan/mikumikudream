# 票 12：最小 GUI 目标。只有 MMDM_QT_ROOT 通过了 tools/verify_qt.py 的钉死校验时，
# 顶层才会 add_subdirectory(src/gui)（判定在 cmake/mmdm_qt.cmake 里，本文件不重复判断）。
if(NOT TARGET Qt6::Widgets)
  message(FATAL_ERROR "src/gui 被加进来了，但没有 Qt6::Widgets —— MMDM_QT_AVAILABLE 的判定被绕过了"
                      "（见 cmake/mmdm_qt.cmake：没验证通过的 Qt 不许进来）")
endif()

# 票 13：主窗口骨架（shell.cpp/h）+ 入口（main.cpp）。GLOB CONFIGURE_DEPENDS ——
# 本目录后续的票（14 视口 / 15 时间轴 / …）加 .cpp 自动进目标，不必来改这一行。
file(GLOB MMDM_GUI_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

# 票 13：嵌入 CPython。**复用 src/cli 的同一份实现**（embedded_python.cpp），不抄第二份 ——
# 于是 GUI 侧脚本的 mmdm 模块（execute_operator 的语义、FlagScopeError、退出码）与 CLI
# 不可能漂：这就是 ADR-0007「GUI 与 Python 是同一批算子的两个前端」在构建层的表达。
add_executable(mmdm_gui ${MMDM_GUI_SOURCES} "${CMAKE_SOURCE_DIR}/src/cli/embedded_python.cpp")
mmdm_apply_common_settings(mmdm_gui)  # /MD（MultiThreadedDLL）+ /utf-8，见 cmake/mmdm_common.cmake

# ★ 票 11：版本号**只有一处来源** —— 顶层 CMakeLists 的 project(MikuMikuDream VERSION …)。
#   --version 与 Help → 关于 读的都是这一个宏（与 src/report 的 manifest 同源：那里也取 PROJECT_VERSION）；
#   main.cpp 里留了 #ifndef ⇒ 少了它编译不过，不会悄悄退回第二份字面量。
target_compile_definitions(mmdm_gui PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

# **动态链接**（ADR-0005：静态链接 Qt 是发布阻断项）。链接 Qt6Core/Gui/Widgets 的导入库，
# 运行期用 <Qt>/bin 下的 DLL ⇒ 终端用户可以替换 Qt 库。
target_link_libraries(mmdm_gui PRIVATE Qt6::Core Qt6::Gui Qt6::Widgets)

# 票 14：视口要用 Qt 的 RHI —— QRhiWidget 在 QtWidgets，而 QRhi / QShader / QRhiDriverInfo
# 在 QtGui。RHI 是**公开 API 但住在模块的私有 include 布局**里
# （<Qt>/include/QtGui/6.11.2/QtGui/rhi/qrhi.h），只有 Qt6::GuiPrivate 会把那个目录带进来
# （Qt 自己的 RHI 例子 rhiwindow 也是这么链的）。
# 纪律：本目标只借它的 **include 路径**。**这是有意识的披露**（tech lead 裁决批准，见票 14 Comments §5）：
# RHI 是公开 API（Qt 文档里的 QRhi / QRhiWidget / QRhiDriverInfo），但它的头装在模块的私有 include
# 布局里 —— 想要 <rhi/qrhi.h> 就得把那一层目录带进来。我们**不含私有符号依赖**：src/gui 里没有一行
# _p.h 私有头、也没有一个未出现在 Qt 文档里的符号（grep -rn "_p.h|private/" src/gui 为空；判定用的
# 是 QRhi::backend()/backendName()/driverInfo()、QRhi::create() 的 InitParams 这些公开 API）。
# 将来 Qt 大版本 / 有人清理链接依赖时：删掉这一行会让 src/gui 编译不过（C1083: rhi/qrhi.h）—— 一眼看到原因。
# 这一条是**构建期**的依赖，运行期仍然只有 Qt6Core/Gui/Widgets 三个 DLL（ADR-0005 的可替换性不变）。
if(NOT TARGET Qt6::GuiPrivate)
  # Qt6_DIR = <Qt>/lib/cmake/Qt6（cmake/mmdm_qt.cmake 已经找到的那一份）；Qt6GuiPrivate 就在它的隔壁。
  # 用 PATHS + NO_DEFAULT_PATH：不重新发明 Qt 的定位，也不受 PATH / CMAKE_PREFIX_PATH 影响。
  get_filename_component(_mmdm_qt_cmake_dir "${Qt6_DIR}/.." ABSOLUTE)
  find_package(Qt6GuiPrivate REQUIRED PATHS "${_mmdm_qt_cmake_dir}/Qt6GuiPrivate" NO_DEFAULT_PATH)
endif()
target_link_libraries(mmdm_gui PRIVATE Qt6::GuiPrivate)

# ---- 算子与模块库：与 CLI 同样的 /WHOLEARCHIVE 整档链接 ----
# 算子靠静态初始化期注册（每个 .cpp 自己 add_operator），而静态库默认只拉被引用的目标文件 ——
# 不整档链接的话 mmdm_gui 里的注册表是**空的**，--python 里每一次 execute_operator 都会
# 报 unknown operator（票 13 的反证②正好钉这条：注册表必须是真的那份）。
set(MMDM_GUI_ALL_LIBS mmdm_operators ${MMDM_MODULE_LIBS})
target_link_libraries(mmdm_gui PRIVATE ${MMDM_GUI_ALL_LIBS})
if(MSVC)
  foreach(lib IN LISTS MMDM_GUI_ALL_LIBS)
    target_link_options(mmdm_gui PRIVATE "/WHOLEARCHIVE:$<TARGET_FILE:${lib}>")
  endforeach()
endif()

# ---- 嵌入 CPython 的链接与运行期（与 src/cli/CMakeLists.txt 同一个纪律）----
# Python3_ROOT_DIR 由 tools/build.bat 传进来（环境事实写在配方里，不靠 PATH）。
find_package(Python3 COMPONENTS Development REQUIRED)
target_link_libraries(mmdm_gui PRIVATE Python3::Python)

if(NOT MMDM_PYTHON_ROOT)
  set(MMDM_PYTHON_ROOT "${Python3_ROOT_DIR}")
endif()
if(NOT MMDM_PYTHON_ROOT OR NOT IS_DIRECTORY "${MMDM_PYTHON_ROOT}")
  message(FATAL_ERROR
    "需要 MMDM_PYTHON_ROOT（Python 安装前缀，用作解释器 home）。tools/build.bat 会传，或自己 -DMMDM_PYTHON_ROOT=...")
endif()
mmdm_apply_baked_python_home(mmdm_gui)

# 票 01：GUI 与 CLI 同一套运行期解析；python3XX.dll 必须像下面那样放在 **exe 旁边**
# （/DELAYLOAD 走不通，实测 LNK1194，见 src/cli/CMakeLists.txt 的那段注释）。
if(WIN32)
  file(GLOB MMDM_GUI_PYTHON_DLLS "${MMDM_PYTHON_ROOT}/python3*.dll" "${MMDM_PYTHON_ROOT}/DLLs/python3*.dll")
  if(NOT MMDM_GUI_PYTHON_DLLS)
    message(FATAL_ERROR "在 ${MMDM_PYTHON_ROOT} 里找不到 python3*.dll，mmdm_gui.exe 运行时加载不了 CPython")
  endif()
  foreach(dll IN LISTS MMDM_GUI_PYTHON_DLLS)
    add_custom_command(TARGET mmdm_gui POST_BUILD
      COMMAND ${CMAKE_COMMAND} -E copy_if_different "${dll}" "$<TARGET_FILE_DIR:mmdm_gui>"
      COMMENT "copy ${dll} next to mmdm_gui.exe")
  endforeach()
endif()

# 运行期搜索路径：把 Qt 的 bin 放进 PATH（SDK 布局下 Qt 自己会从 DLL 位置推出 plugins 目录，
# 所以 offscreen 平台插件不需要额外设置；票 14 的视口要多一条 RHI 后端断言）。
get_filename_component(_mmdm_qt_root "${Qt6_DIR}/../../.." ABSOLUTE)
message(STATUS "[INFO] mmdm_gui 运行前把 ${_mmdm_qt_root}/bin 放进 PATH"
               "（发布包则把 Qt6Core/Gui/Widgets 的 DLL 放到 exe 旁边；见 docs/build/qt-gui.md）")
message(STATUS "embedded CPython home: ${MMDM_PYTHON_ROOT}（mmdm_gui；实现复用 src/cli/embedded_python.cpp）")
