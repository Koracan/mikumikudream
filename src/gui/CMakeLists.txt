# Qt 的变量写在调用 find_package 的作用域里，故这里再调一次。
find_package(Qt6 REQUIRED COMPONENTS Core Gui Widgets Qml Quick QuickControls2 ShaderTools)
if(NOT TARGET Qt6::Quick OR NOT TARGET Qt6::QuickControls2 OR NOT TARGET Qt6::Qml OR NOT TARGET Qt6::Widgets)
  message(FATAL_ERROR "src/gui is in the build but Widgets / Quick / Qml / QuickControls2 are not: the Qt gate was"
                      " bypassed (see cmake/mmdm_qt.cmake)")
endif()

file(GLOB MMDM_GUI_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

# gpu_render 在别的目录，GLOB 看不到，故逐条列出。
set(MMDM_GUI_GPU_RENDER_SOURCES
  "${CMAKE_SOURCE_DIR}/src/gpu_render/gpu_frame.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/interface_layer_renderers.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/offscreen_frame.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/render_core.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/shader_source.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/texture_table.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/viewport_rhi.cpp"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/bone_overlay_layer.cpp")

add_executable(mmdm_gui ${MMDM_GUI_SOURCES} ${MMDM_GUI_GPU_RENDER_SOURCES})
mmdm_apply_common_settings(mmdm_gui)

# 后端对象带 Q_PROPERTY 与信号，需要 moc。
set_target_properties(mmdm_gui PROPERTIES AUTOMOC ON)

mmdm_attach_version_resource(mmdm_gui "MikuMikuDream window")
mmdm_attach_package_dependencies(mmdm_gui lib python)

# QML 编进 exe，不依赖磁盘路径。
file(GLOB MMDM_GUI_QML CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/qml/*.qml")
qt_add_resources(mmdm_gui "mmdm_gui_qml"
  PREFIX "/qml"
  BASE "${CMAKE_CURRENT_SOURCE_DIR}/qml"
  FILES ${MMDM_GUI_QML}
)

#   着色器在构建期烘成 .qsb。变体必须逐条点名：qsb 6.11 不点名就只出 SPIR-V，而两个后端各要一份（GLSL/ES 不在这次射程内）。
file(GLOB MMDM_GUI_SHADERS CONFIGURE_DEPENDS
  "${CMAKE_SOURCE_DIR}/src/gpu_render/shaders/*.vert"
  "${CMAKE_SOURCE_DIR}/src/gpu_render/shaders/*.frag")
qt_add_shaders(mmdm_gui "mmdm_gui_shaders"
  PREFIX "/shaders"
  BASE "${CMAKE_SOURCE_DIR}/src/gpu_render/shaders"
  FILES ${MMDM_GUI_SHADERS}
  NOGLSL
  NOMSL
  HLSL 50
)

target_link_libraries(mmdm_gui PRIVATE
  Qt6::Gui
  Qt6::Widgets
  Qt6::Qml
  Qt6::Quick
  Qt6::QuickControls2
  mmdm_host
  mmdm_version
)

# Vulkan 的头进仓库（third_party/vulkan-headers）：Qt 的 rhi 头用 __has_include(<vulkan/vulkan.h>) 决定要不要
# 声明 QRhiVulkanInitParams，于是"这一版有没有 Vulkan"由这条 include 路径决定，不由构建机上装了什么决定。
set(MMDM_VULKAN_HEADERS "${CMAKE_SOURCE_DIR}/third_party/vulkan-headers/include")
if(NOT EXISTS "${MMDM_VULKAN_HEADERS}/vulkan/vulkan.h")
  message(FATAL_ERROR "the vendored Vulkan headers are missing: ${MMDM_VULKAN_HEADERS}/vulkan/vulkan.h is not "
                      "there, so this build would silently come out without Vulkan. Fetch them with"
                      " `mise run fetch_vendor_refs`.")
endif()
target_include_directories(mmdm_gui PRIVATE "${MMDM_VULKAN_HEADERS}")

# RHI 头文件在 Qt 的私有 include 路径。
if(NOT TARGET Qt6::GuiPrivate)
  get_filename_component(_mmdm_qt_cmake_dir "${Qt6_DIR}/.." ABSOLUTE)
  find_package(Qt6GuiPrivate REQUIRED PATHS "${_mmdm_qt_cmake_dir}/Qt6GuiPrivate" NO_DEFAULT_PATH)
endif()
target_link_libraries(mmdm_gui PRIVATE Qt6::GuiPrivate)

# 请求跑在嵌入的 CPython 上，DLL 放在 exe 旁。
mmdm_find_python3()
target_link_libraries(mmdm_gui PRIVATE mmdm_python_host Python3::Python)

if(NOT MMDM_PYTHON_ROOT)
  set(MMDM_PYTHON_ROOT "${Python3_ROOT_DIR}")
endif()
if(NOT MMDM_PYTHON_ROOT OR NOT IS_DIRECTORY "${MMDM_PYTHON_ROOT}")
  message(FATAL_ERROR "需要 MMDM_PYTHON_ROOT（Python 安装前缀，用作解释器 home）。tools/build.py 会传，或自己 -DMMDM_PYTHON_ROOT=...")
endif()

# 语言目录整份摆到 exe 旁，tr() 按那个路径找。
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

# python_scripts 目录整份摆到 exe 旁：先删再拷，挪过位置的脚本才不会留在构建产物里。
set(MMDM_PYTHON_SCRIPTS_SOURCE "${CMAKE_SOURCE_DIR}/src/python_scripts")
if(CMAKE_RUNTIME_OUTPUT_DIRECTORY)
  set(MMDM_PYTHON_SCRIPTS_DEPLOYED "${CMAKE_RUNTIME_OUTPUT_DIRECTORY}/python_scripts")
else()
  set(MMDM_PYTHON_SCRIPTS_DEPLOYED "${CMAKE_BINARY_DIR}/python_scripts")
endif()
add_custom_target(mmdm_gui_python_scripts ALL
  COMMAND ${CMAKE_COMMAND} -E rm -rf "${MMDM_PYTHON_SCRIPTS_DEPLOYED}"
  COMMAND ${CMAKE_COMMAND} -E copy_directory "${MMDM_PYTHON_SCRIPTS_SOURCE}" "${MMDM_PYTHON_SCRIPTS_DEPLOYED}"
  COMMENT "copy src/python_scripts next to mmdm_gui.exe")
add_dependencies(mmdm_gui mmdm_gui_python_scripts)

# plugins 目录整份摆到 exe 旁：先删再拷，改过名的插件目录才不会留在构建产物里。
set(MMDM_PLUGINS_SOURCE "${CMAKE_SOURCE_DIR}/plugins")
if(CMAKE_RUNTIME_OUTPUT_DIRECTORY)
  set(MMDM_PLUGINS_DEPLOYED "${CMAKE_RUNTIME_OUTPUT_DIRECTORY}/plugins")
else()
  set(MMDM_PLUGINS_DEPLOYED "${CMAKE_BINARY_DIR}/plugins")
endif()
add_custom_target(mmdm_gui_plugins ALL
  COMMAND ${CMAKE_COMMAND} -E rm -rf "${MMDM_PLUGINS_DEPLOYED}"
  COMMAND ${CMAKE_COMMAND} -E copy_directory "${MMDM_PLUGINS_SOURCE}" "${MMDM_PLUGINS_DEPLOYED}"
  COMMENT "copy plugins next to mmdm_gui.exe")
add_dependencies(mmdm_gui mmdm_gui_plugins)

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
