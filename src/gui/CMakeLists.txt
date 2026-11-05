if(NOT TARGET Qt6::Widgets)
  message(FATAL_ERROR "src/gui 被加进来了，但没有 Qt6::Widgets —— MMDM_QT_AVAILABLE 的判定被绕过了"
                      "（见 cmake/mmdm_qt.cmake：没验证通过的 Qt 不许进来）")
endif()

file(GLOB MMDM_GUI_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

#   src/gpu_render 是一组源文件，不是一个 target：GLOB 只认本层，子文件夹要在这里逐份登记。
set(MMDM_GPU_RENDER_SOURCES
  "${CMAKE_SOURCE_DIR}/src/gpu_render/gpu_frame.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/offscreen_frame.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/render_core.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/skin_arms.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/texture_table.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/viewport_rhi.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/bone_overlay_layer.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/interface_layer_renderers.cpp")

add_executable(mmdm_gui ${MMDM_GUI_SOURCES} ${MMDM_GPU_RENDER_SOURCES}
  "${CMAKE_SOURCE_DIR}/src/cli/embedded_python.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/embedded_python_module.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/embedded_python_host.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/api_json.cpp")
mmdm_apply_common_settings(mmdm_gui)

target_compile_definitions(mmdm_gui PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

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

#  菜单行按数据根下的相对路径指向一个脚本，而开发版的数据根就是 exe 所在目录：与 i18n 那份一样，
#  整份目录摆到 exe 旁边（目录里可以有不落在菜单上的模块，所以搬的是目录，不是一张名单）。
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

target_link_libraries(mmdm_gui PRIVATE Qt6::Core Qt6::Gui Qt6::Widgets)

if(NOT TARGET Qt6::GuiPrivate)
  get_filename_component(_mmdm_qt_cmake_dir "${Qt6_DIR}/.." ABSOLUTE)
  find_package(Qt6GuiPrivate REQUIRED PATHS "${_mmdm_qt_cmake_dir}/Qt6GuiPrivate" NO_DEFAULT_PATH)
endif()
target_link_libraries(mmdm_gui PRIVATE Qt6::GuiPrivate)

set(MMDM_GUI_ALL_LIBS mmdm_operators ${MMDM_MODULE_LIBS})
target_link_libraries(mmdm_gui PRIVATE mmdm_registration ${MMDM_GUI_ALL_LIBS})

#   器械（不进包）：把这一台前台自己的入口表打成机读行，判据读它的 stdout，不读 src/ 下的文本。
#   它编译的是产品自己那两份声明（entries.cpp / param_groups.cpp），所以它报的就是产品的那一份。
add_executable(window_entries_report "${CMAKE_SOURCE_DIR}/tests/window_entries_report.cpp"
  "${CMAKE_CURRENT_SOURCE_DIR}/entries.cpp"
  "${CMAKE_CURRENT_SOURCE_DIR}/param_groups.cpp")
mmdm_apply_common_settings(window_entries_report)
target_link_libraries(window_entries_report PRIVATE Qt6::Core ${MMDM_GUI_ALL_LIBS})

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
message(STATUS "[INFO] mmdm_gui 运行前把 ${_mmdm_qt_root}/bin 放进 PATH"
               "（发布包则把 Qt6Core/Gui/Widgets 的 DLL 放到 exe 旁边；见 docs/build/qt-gui.md）")
message(STATUS "embedded CPython home: ${MMDM_PYTHON_ROOT}（mmdm_gui；实现复用 src/cli 那三份 embedded_python 与 src/cli/api_json.cpp）")
