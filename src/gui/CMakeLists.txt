if(NOT TARGET Qt6::Widgets)
  message(FATAL_ERROR "src/gui 被加进来了，但没有 Qt6::Widgets —— MMDM_QT_AVAILABLE 的判定被绕过了"
                      "（见 cmake/mmdm_qt.cmake：没验证通过的 Qt 不许进来）")
endif()

file(GLOB MMDM_GUI_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

#   src/gpu_render 是一组源文件，不是一个 target：GLOB 只认本层，子文件夹要在这里逐份登记。
#   gpu 那一格与它的画法一起进这一版：渲染器表那一格由界面层交（gpu_frame + interface_layer_renderers），
#   没有界面层的版本一份都不携带。
set(MMDM_GUI_GPU_RENDER_SOURCES
  "${CMAKE_SOURCE_DIR}/src/gpu_render/gpu_frame.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/interface_layer_renderers.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/offscreen_frame.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/render_core.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/texture_table.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/viewport_rhi.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/bone_overlay_layer.cpp")

add_executable(mmdm_gui ${MMDM_GUI_SOURCES} ${MMDM_GUI_GPU_RENDER_SOURCES})
mmdm_apply_common_settings(mmdm_gui)

target_compile_definitions(mmdm_gui PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

#   这一枚只认识新三层：会话、算子、宿主。它的链接行里不出现旧的会话库与算子库 —— 那两个库是下一票要删的东西。
target_link_libraries(mmdm_gui PRIVATE
  Qt6::Widgets
  mmdm_host_next
  mmdm_operators_next
  mmdm_session_next
)

#   RHI 那几张头（rhi/qrhi.h）在 Qt 的私有 include 路径里，所以这一枚要这条私有依赖；
#   与平台能力无关：这一层一个平台能力都不问。
if(NOT TARGET Qt6::GuiPrivate)
  get_filename_component(_mmdm_qt_cmake_dir "${Qt6_DIR}/.." ABSOLUTE)
  find_package(Qt6GuiPrivate REQUIRED PATHS "${_mmdm_qt_cmake_dir}/Qt6GuiPrivate" NO_DEFAULT_PATH)
endif()
target_link_libraries(mmdm_gui PRIVATE Qt6::GuiPrivate)

#   一段脚本要解释器：解释器与名空间来自宿主那一层，模块是这一层自己的（gui/python_module.cpp）。
find_package(Python3 COMPONENTS Development REQUIRED)
target_link_libraries(mmdm_gui PRIVATE
  mmdm_python_host
  Python3::Python
)

if(NOT MMDM_PYTHON_ROOT)
  set(MMDM_PYTHON_ROOT "${Python3_ROOT_DIR}")
endif()
if(NOT MMDM_PYTHON_ROOT OR NOT IS_DIRECTORY "${MMDM_PYTHON_ROOT}")
  message(FATAL_ERROR
    "需要 MMDM_PYTHON_ROOT（Python 安装前缀，用作解释器 home）。tools/build.bat 会传，或自己 -DMMDM_PYTHON_ROOT=...")
endif()

#   语言目录：tr() 在 <exe 目录>/i18n/catalog.tsv 找它，同一份目录摆到 exe 旁边，不在这里再抄一份内容。
set(MMDM_I18N_CATALOG "${CMAKE_SOURCE_DIR}/i18n/catalog.tsv")
if(CMAKE_RUNTIME_OUTPUT_DIRECTORY)
  set(MMDM_I18N_CATALOG_DEPLOYED "${CMAKE_RUNTIME_OUTPUT_DIRECTORY}/i18n/catalog.tsv")
else()
  set(MMDM_I18N_CATALOG_DEPLOYED "${CMAKE_BINARY_DIR}/i18n/catalog.tsv")
endif()
add_custom_command(
  OUTPUT "${MMDM_I18N_CATALOG_DEPLOYED}"
  COMMAND ${CMAKE_COMMAND} -E copy_if_different "${MMDM_I18N_CATALOG}" "${MMDM_I18N_CATALOG_DEPLOYED}"
  DEPENDS "${MMDM_I18N_CATALOG}"
  COMMENT "copy i18n/catalog.tsv next to mmdm_gui.exe")
add_custom_target(mmdm_gui_i18n_catalog ALL DEPENDS "${MMDM_I18N_CATALOG_DEPLOYED}")
add_dependencies(mmdm_gui mmdm_gui_i18n_catalog)

#   菜单行按数据根下的相对路径指向一个脚本，而开发版的数据根就是 exe 所在目录：与 i18n 那份一样，
#   整份目录摆到 exe 旁边（目录里可以有不落在菜单上的模块，所以搬的是目录，不是一张名单）。
set(MMDM_PYTHON_SCRIPTS_SOURCE "${CMAKE_SOURCE_DIR}/src/python_scripts")
if(CMAKE_RUNTIME_OUTPUT_DIRECTORY)
  set(MMDM_PYTHON_SCRIPTS_DEPLOYED "${CMAKE_RUNTIME_OUTPUT_DIRECTORY}/python_scripts")
else()
  set(MMDM_PYTHON_SCRIPTS_DEPLOYED "${CMAKE_BINARY_DIR}/python_scripts")
endif()
add_custom_target(mmdm_gui_python_scripts ALL
  COMMAND ${CMAKE_COMMAND} -E copy_directory "${MMDM_PYTHON_SCRIPTS_SOURCE}" "${MMDM_PYTHON_SCRIPTS_DEPLOYED}"
  COMMENT "copy src/python_scripts next to mmdm_gui.exe")
add_dependencies(mmdm_gui mmdm_gui_python_scripts)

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

get_filename_component(_mmdm_qt_root "${Qt6_DIR}/../../.." ABSOLUTE)
message(STATUS "[INFO] mmdm_gui 运行前把 ${_mmdm_qt_root}/bin 放进 PATH")
