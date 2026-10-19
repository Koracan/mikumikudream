#   session_host.cpp：--session 那一条手势（起一台没有界面层的后台宿主 / 让它退 / 宿主自己那一条）。
#   它只经 control/host.h 与 control/control_port.h 那两条缝与宿主说话 —— 这一个可执行目标因此
#   仍然是**不链 Qt** 的那个（库图那一条判据读的就是这里的链接行）。
#
#   control_port_interface.cpp：这个前端**组合进来的界面层那一半** —— 它没有界面层，所以给的是
#   空的那一份。窗口那个前端链的是 src/gui 那一份，于是"这台宿主服务哪些请求"由**链进哪一个前端**
#   决定（编译期），而两个前端读的是同一份端口核心。
#
#   interface_layer_operators.cpp：这个前端**组合进来的界面层算子清单** —— 它没有界面层，所以给的是
#   空表。窗口那个前端链的是 src/gui 那一份，于是"这一版程序有哪些算子"由**链进哪一个前端**决定。
add_executable(mmdm main.cpp embedded_python.cpp api_json.cpp session_host.cpp
  embedded_python_module.cpp embedded_python_host.cpp control_port_interface.cpp
  interface_layer_operators.cpp interface_layer_renderers.cpp)

mmdm_apply_common_settings(mmdm)

# --api-json 报的那一份版本必须与 --version / manifest 是**同一个** MMDM_VERSION
# （照 src/gui/CMakeLists.txt 的既有做法；不烘进去的话那份文档里会是另一处版本字面量）。
target_compile_definitions(mmdm PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

# mmdm_operators 是算子 API 那个叶子库（每一个模块库都链它，见各自的 CMakeLists），这里点名是为了让
# 命令行这一份链接行自己说得清"它链算子 API"。
set(MMDM_ALL_LIBS mmdm_operators ${MMDM_MODULE_LIBS})

# mmdm_registration 单独一条：注册表**从清单长出来** —— 组合根引用了每一个模块的清单函数，而这些清单
# 引用了每一条算子的工厂，于是"哪条算子被链进来"由编译期与链接期说了算，不再由链接器的裁剪开关决定。
# 票 04 因此把这一圈 /WHOLEARCHIVE 删掉了：票 02 已经证明去掉它之后快照逐字节相同、四组判据全绿，
# 也就是说它不再承担正确性（留一条没人解释的链接选项，比删掉它更危险）。
target_link_libraries(mmdm PRIVATE mmdm_registration ${MMDM_ALL_LIBS})

find_package(Python3 COMPONENTS Development REQUIRED)
target_link_libraries(mmdm PRIVATE Python3::Python)

if(NOT MMDM_PYTHON_ROOT)
  set(MMDM_PYTHON_ROOT "${Python3_ROOT_DIR}")
endif()
if(NOT MMDM_PYTHON_ROOT OR NOT IS_DIRECTORY "${MMDM_PYTHON_ROOT}")
  message(FATAL_ERROR
    "需要 MMDM_PYTHON_ROOT（Python 安装前缀，用作解释器 home）。tools/build.bat 会传，或自己 -DMMDM_PYTHON_ROOT=...")
endif()
mmdm_apply_baked_python_home(mmdm)

if(WIN32)
  file(GLOB MMDM_PYTHON_DLLS "${MMDM_PYTHON_ROOT}/python3*.dll" "${MMDM_PYTHON_ROOT}/DLLs/python3*.dll")
  if(NOT MMDM_PYTHON_DLLS)
    message(FATAL_ERROR "在 ${MMDM_PYTHON_ROOT} 里找不到 python3*.dll，mmdm.exe 运行时加载不了 CPython")
  endif()
  foreach(dll IN LISTS MMDM_PYTHON_DLLS)
    add_custom_command(TARGET mmdm POST_BUILD
      COMMAND ${CMAKE_COMMAND} -E copy_if_different "${dll}" "$<TARGET_FILE_DIR:mmdm>"
      COMMENT "copy ${dll} next to mmdm.exe")
  endforeach()
endif()

message(STATUS "embedded CPython home: ${MMDM_PYTHON_ROOT} (libs ${Python3_LIBRARIES})")
