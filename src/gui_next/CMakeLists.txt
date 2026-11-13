if(NOT TARGET Qt6::Widgets)
  message(FATAL_ERROR "src/gui_next 被加进来了，但没有 Qt6::Widgets —— MMDM_QT_AVAILABLE 的判定被绕过了"
                      "（见 cmake/mmdm_qt.cmake：没验证通过的 Qt 不许进来）")
endif()

file(GLOB MMDM_GUI_NEXT_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_executable(mmdm_gui_next ${MMDM_GUI_NEXT_SOURCES})
mmdm_apply_common_settings(mmdm_gui_next)

target_compile_definitions(mmdm_gui_next PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

#   这棵影子树只认识新三层：会话、算子、宿主。它的链接行里不出现 mmdm_session / mmdm_operators /
#   mmdm_control —— 那三个库是下一票要删的东西，这一枚可执行文件存在的意义之一就是不经过它们。
target_link_libraries(mmdm_gui_next PRIVATE
  Qt6::Widgets
  mmdm_host_next
  mmdm_operators_next
  mmdm_session_next
)

#   语言目录与旧那一枚共用一份（i18n/catalog.tsv 摆在 exe 旁边）：同一份目录，不在这里再复制一遍。
if(TARGET mmdm_gui_i18n_catalog)
  add_dependencies(mmdm_gui_next mmdm_gui_i18n_catalog)
endif()

get_filename_component(_mmdm_qt_root "${Qt6_DIR}/../../.." ABSOLUTE)
message(STATUS "[INFO] mmdm_gui_next 运行前把 ${_mmdm_qt_root}/bin 放进 PATH")
