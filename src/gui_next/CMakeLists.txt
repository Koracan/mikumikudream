if(NOT TARGET Qt6::Widgets)
  message(FATAL_ERROR "src/gui_next 被加进来了，但没有 Qt6::Widgets —— MMDM_QT_AVAILABLE 的判定被绕过了"
                      "（见 cmake/mmdm_qt.cmake：没验证通过的 Qt 不许进来）")
endif()

file(GLOB MMDM_GUI_NEXT_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

#   src/gpu_render 是一组源文件，不是一个 target：GLOB 只认本层，子文件夹要在这里逐份登记。
#   gpu 那一格与它的画法一起进这一版：渲染器表那一格由界面层交（gpu_frame + interface_layer_renderers），
#   没有界面层的版本一份都不携带。
set(MMDM_GUI_NEXT_GPU_RENDER_SOURCES
  "${CMAKE_SOURCE_DIR}/src/gpu_render/gpu_frame.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/interface_layer_renderers.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/offscreen_frame.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/render_core.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/texture_table.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/viewport_rhi.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/bone_overlay_layer.cpp")

add_executable(mmdm_gui_next ${MMDM_GUI_NEXT_SOURCES} ${MMDM_GUI_NEXT_GPU_RENDER_SOURCES})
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

#   RHI 那几张头（rhi/qrhi.h）在 Qt 的私有 include 路径里，所以这一枚与旧那一枚是同一条私有依赖；
#   与平台能力无关：这一层一个平台能力都不问。
if(NOT TARGET Qt6::GuiPrivate)
  get_filename_component(_mmdm_qt_cmake_dir "${Qt6_DIR}/.." ABSOLUTE)
  find_package(Qt6GuiPrivate REQUIRED PATHS "${_mmdm_qt_cmake_dir}/Qt6GuiPrivate" NO_DEFAULT_PATH)
endif()
target_link_libraries(mmdm_gui_next PRIVATE Qt6::GuiPrivate)

#   语言目录与旧那一枚共用一份（i18n/catalog.tsv 摆在 exe 旁边）：同一份目录，不在这里再复制一遍。
if(TARGET mmdm_gui_i18n_catalog)
  add_dependencies(mmdm_gui_next mmdm_gui_i18n_catalog)
endif()

get_filename_component(_mmdm_qt_root "${Qt6_DIR}/../../.." ABSOLUTE)
message(STATUS "[INFO] mmdm_gui_next 运行前把 ${_mmdm_qt_root}/bin 放进 PATH")
