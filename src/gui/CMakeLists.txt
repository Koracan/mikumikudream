# 票 12：最小 GUI 目标。只有 MMDM_QT_ROOT 通过了 tools/verify_qt.py 的钉死校验时，
# 顶层才会 add_subdirectory(src/gui)（判定在 cmake/mmdm_qt.cmake 里，本文件不重复判断）。
if(NOT TARGET Qt6::Widgets)
  message(FATAL_ERROR "src/gui 被加进来了，但没有 Qt6::Widgets —— MMDM_QT_AVAILABLE 的判定被绕过了"
                      "（见 cmake/mmdm_qt.cmake：没验证通过的 Qt 不许进来）")
endif()

add_executable(mmdm_gui main.cpp)
mmdm_apply_common_settings(mmdm_gui)  # /MD（MultiThreadedDLL）+ /utf-8，见 cmake/mmdm_common.cmake

# **动态链接**（ADR-0005：静态链接 Qt 是发布阻断项）。链接 Qt6Core/Gui/Widgets 的导入库，
# 运行期用 <Qt>/bin 下的 DLL ⇒ 终端用户可以替换 Qt 库。
target_link_libraries(mmdm_gui PRIVATE Qt6::Core Qt6::Gui Qt6::Widgets)

# 运行期搜索路径：把 Qt 的 bin 放进 PATH（SDK 布局下 Qt 自己会从 DLL 位置推出 plugins 目录，
# 所以 offscreen 平台插件不需要额外设置；票 13 的视口要多一条 RHI 后端断言）。
get_filename_component(_mmdm_qt_root "${Qt6_DIR}/../../.." ABSOLUTE)
message(STATUS "[INFO] mmdm_gui 运行前把 ${_mmdm_qt_root}/bin 放进 PATH"
               "（发布包则把 Qt6Core/Gui/Widgets 的 DLL 放到 exe 旁边；见 docs/build/qt-gui.md）")
