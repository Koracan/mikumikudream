add_executable(mmdm main.cpp embedded_python.cpp)

mmdm_apply_common_settings(mmdm)

# 算子靠静态初始化期注册（每个 .cpp 自己 add_operator），静态库默认只拉被引用的目标文件，
# 那些“只注册不导出符号”的目标文件会被丢掉 —— 所以整档链接（/WHOLEARCHIVE）。
# 后续票的模块库同样处理；MMDM_MODULE_LIBS 由顶层在 add_subdirectory(src/cli) 之前取好（plan §2）。
set(MMDM_ALL_LIBS mmdm_operators ${MMDM_MODULE_LIBS})

target_link_libraries(mmdm PRIVATE ${MMDM_ALL_LIBS})

if(MSVC)
  foreach(lib IN LISTS MMDM_ALL_LIBS)
    target_link_options(mmdm PRIVATE "/WHOLEARCHIVE:$<TARGET_FILE:${lib}>")
  endforeach()
endif()

# ---- 嵌入 CPython（plan §6）----
# Python3_ROOT_DIR 由 tools/build.bat 传进来（环境事实写在配方里，不靠 PATH）。
find_package(Python3 COMPONENTS Development REQUIRED)
target_link_libraries(mmdm PRIVATE Python3::Python)

# 解释器 home 编译期写死：运行期环境是空的，不能指望 CPython 自己去注册表/相对路径探测。
# 注意：只找 Development 组件时 FindPython3 不会给 Python3_EXECUTABLE，只能从 ROOT_DIR 来。
# 运行期允许用环境变量 MMDM_PYTHON_HOME 覆盖。
if(NOT MMDM_PYTHON_ROOT)
  set(MMDM_PYTHON_ROOT "${Python3_ROOT_DIR}")
endif()
if(NOT MMDM_PYTHON_ROOT OR NOT IS_DIRECTORY "${MMDM_PYTHON_ROOT}")
  message(FATAL_ERROR
    "需要 MMDM_PYTHON_ROOT（Python 安装前缀，用作解释器 home）。tools/build.bat 会传，或自己 -DMMDM_PYTHON_ROOT=...")
endif()
file(TO_CMAKE_PATH "${MMDM_PYTHON_ROOT}" MMDM_PYTHON_ROOT)
target_compile_definitions(mmdm PRIVATE MMDM_PYTHON_HOME="${MMDM_PYTHON_ROOT}")

# python3XX.dll 必须能被加载：拷到 mmdm.exe 旁边（不然跑不跑得起来全看运气/PATH）。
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
