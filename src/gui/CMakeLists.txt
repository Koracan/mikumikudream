#   This directory asks for Qt itself: the versionless commands below read variables that Qt's package sets in the
#   scope that called find_package, and cmake/mmdm_qt.cmake calls it inside a function.
find_package(Qt6 REQUIRED COMPONENTS Core Gui Qml Quick QuickControls2)
if(NOT TARGET Qt6::Quick OR NOT TARGET Qt6::QuickControls2 OR NOT TARGET Qt6::Qml)
  message(FATAL_ERROR "src/gui is in the build but Quick / Qml / QuickControls2 are not: the Qt gate was bypassed"
                      " (see cmake/mmdm_qt.cmake)")
endif()

file(GLOB MMDM_GUI_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

#   The renderer table and --picture need the gpu grid that lives beside the window: those sources are listed one by
#   one because they live in another directory (a GLOB sees this layer only).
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

#   The backend objects of this window carry Q_PROPERTY and signals, so the scene can read them without a C++ accessor
#   per cell: moc has to run over them, and this is the one target in the tree that has any.
set_target_properties(mmdm_gui PROPERTIES AUTOMOC ON)

target_compile_definitions(mmdm_gui PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

#   The QML sources travel inside the executable: the window must not depend on a path on disk.
file(GLOB MMDM_GUI_QML CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/qml/*.qml")
qt_add_resources(mmdm_gui "mmdm_gui_qml"
  PREFIX "/qml"
  BASE "${CMAKE_CURRENT_SOURCE_DIR}/qml"
  FILES ${MMDM_GUI_QML}
)

target_link_libraries(mmdm_gui PRIVATE
  Qt6::Gui
  Qt6::Qml
  Qt6::Quick
  Qt6::QuickControls2
  mmdm_host
)

#   RHI's headers (rhi/qrhi.h) live in Qt's private include path, so this target asks for it; it asks no platform
#   capability.
if(NOT TARGET Qt6::GuiPrivate)
  get_filename_component(_mmdm_qt_cmake_dir "${Qt6_DIR}/.." ABSOLUTE)
  find_package(Qt6GuiPrivate REQUIRED PATHS "${_mmdm_qt_cmake_dir}/Qt6GuiPrivate" NO_DEFAULT_PATH)
endif()
target_link_libraries(mmdm_gui PRIVATE Qt6::GuiPrivate)

#   The control port and the API document come from the host layer; the interpreter a request would run on is the
#   embedded CPython, so the DLLs sit next to this exe.
find_package(Python3 COMPONENTS Development REQUIRED)
target_link_libraries(mmdm_gui PRIVATE mmdm_python_host Python3::Python)

if(NOT MMDM_PYTHON_ROOT)
  set(MMDM_PYTHON_ROOT "${Python3_ROOT_DIR}")
endif()
if(NOT MMDM_PYTHON_ROOT OR NOT IS_DIRECTORY "${MMDM_PYTHON_ROOT}")
  message(FATAL_ERROR "需要 MMDM_PYTHON_ROOT（Python 安装前缀，用作解释器 home）。tools/build.py 会传，或自己 -DMMDM_PYTHON_ROOT=...")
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
message(STATUS "[INFO] mmdm_gui runs after ${_mmdm_qt_root}/bin is on PATH (the QML modules come from ${_mmdm_qt_root}/qml)")
