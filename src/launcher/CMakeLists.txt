#   双击入口：Windows 上窗口本体是 console 子系统，直接双击会带出它自己的控制台窗口。这一层只把命令行原样交给它、
#   以 CREATE_NO_WINDOW 起它，然后立刻退出；失败用 MessageBox 说，因为这时没有终端可写。
add_executable(mmdm_launcher main.cpp)
mmdm_apply_common_settings(mmdm_launcher)
set_target_properties(mmdm_launcher PROPERTIES WIN32_EXECUTABLE ON)
mmdm_attach_version_resource(mmdm_launcher "MikuMikuDream window launcher")
target_compile_definitions(mmdm_launcher PRIVATE MMDM_WINDOW_PROGRAM="$<TARGET_FILE_NAME:mmdm_gui>")
add_dependencies(mmdm_launcher mmdm_gui)
