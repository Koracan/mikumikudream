if(NOT TARGET Qt6::Widgets)
  message(FATAL_ERROR "src/gui 被加进来了，但没有 Qt6::Widgets —— MMDM_QT_AVAILABLE 的判定被绕过了"
                      "（见 cmake/mmdm_qt.cmake：没验证通过的 Qt 不许进来）")
endif()

file(GLOB MMDM_GUI_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

#   嵌进来的那一组源文件是**两个前端共用**的那一半（不是第二份实现）：解释器的起停与那两个出口
#   （src/cli/embedded_python*.cpp 那三份）与机器可读的那一份出口（api_json.cpp）。两者都只读注册表与那几张声明表，
#   `mmdm_gui --api-json` 于是与 `mmdm --api-json` 是**同一份渲染**，差别只在"这个前端有哪几层"。
add_executable(mmdm_gui ${MMDM_GUI_SOURCES}
  "${CMAKE_SOURCE_DIR}/src/cli/embedded_python.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/embedded_python_module.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/embedded_python_host.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/api_json.cpp")
mmdm_apply_common_settings(mmdm_gui)  # /MD（MultiThreadedDLL）+ /utf-8，见 cmake/mmdm_common.cmake

target_compile_definitions(mmdm_gui PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

# 界面文案目录：tr() 在**运行期**按 exe 同级的 i18n/catalog.tsv 读它（不是编进去的字符串）。
# 走一遍真实文件，构建图上就多了一条「目录变了要重建」的边。
# 源文件在 <repo>/i18n/：src/ 下每个文件的后缀都必须已经分类，而 ADR-0016 要求行尾规则住在
# 那棵树旁边（i18n/.gitattributes），两者相遇时搬的是目录，不是规则。
set(MMDM_I18N_CATALOG "${CMAKE_SOURCE_DIR}/i18n/catalog.tsv")
# 部署到**exe 同级**（tr() 按 applicationDirPath() 找它），不是 src/gui 的二进制目录。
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

# **动态链接**（静态链接 Qt 是发布阻断项）。链接 Qt6Core/Gui/Widgets 的导入库，
target_link_libraries(mmdm_gui PRIVATE Qt6::Core Qt6::Gui Qt6::Widgets)

# 纪律：本目标只借它的 **include 路径**（这是有意识的披露）。
if(NOT TARGET Qt6::GuiPrivate)
  get_filename_component(_mmdm_qt_cmake_dir "${Qt6_DIR}/.." ABSOLUTE)
  find_package(Qt6GuiPrivate REQUIRED PATHS "${_mmdm_qt_cmake_dir}/Qt6GuiPrivate" NO_DEFAULT_PATH)
endif()
target_link_libraries(mmdm_gui PRIVATE Qt6::GuiPrivate)

set(MMDM_GUI_ALL_LIBS mmdm_operators ${MMDM_MODULE_LIBS})
# mmdm_registration 单独一条（与命令行那个程序同一处）：注册表从清单长出来，这个前端也在 main() 的
# 第一句装一次。
target_link_libraries(mmdm_gui PRIVATE mmdm_registration ${MMDM_GUI_ALL_LIBS})
if(MSVC)
  foreach(lib IN LISTS MMDM_GUI_ALL_LIBS)
    target_link_options(mmdm_gui PRIVATE "/WHOLEARCHIVE:$<TARGET_FILE:${lib}>")
  endforeach()
endif()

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
