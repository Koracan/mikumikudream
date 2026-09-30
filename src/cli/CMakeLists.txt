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

# ---- 票 01：运行期相对 exe 定位 CPython（home 不再只有编译期那一条）----
# ★ 为什么这里**没有** /DELAYLOAD:python3XX.dll ★
# 直觉上应该延迟加载（包的布局是 exe 在根、运行时在 python/，加载器不会去那里找它）。
# 实测不行：链接器直接拒绝 ——
#   LINK : fatal error LNK1194: 无法延迟加载 python314.dll，原因在于数据符号
#   __imp_PyExc_RuntimeError 的导入；链接时不使用 /DELAYLOAD:python314.dll
# 这条不是我们的用法问题：/DELAYLOAD 只适用于函数导入，而 CPython 的 C-API 里有一大批
# **数据符号**（PyExc_* / Py_True / Py_None …），src/cli/embedded_python.cpp 确实要用
# PyExc_RuntimeError 等 —— 所以 python3XX.dll 必须在进程启动时就能被加载器找到。
# 结论（包的布局照此办，见票 06）：python3XX.dll 放在 **exe 旁边**（加载器找得到），
# 标准库（python3XX.zip / Lib）留在 python/ 里，由运行期的 home 指过去。
# 解释器 home 不再是编译期写死就算（票 01）：运行期先找 exe 旁的 python/，找不到才回退
# 到下面这一条。它仍然要烘进去（回退路径 + ABI 对账的期望值都取自它），但不再是唯一来源。
# 注意：只找 Development 组件时 FindPython3 不会给 Python3_EXECUTABLE，只能从 ROOT_DIR 来。
# 运行期允许用环境变量 MMDM_PYTHON_HOME 覆盖。
if(NOT MMDM_PYTHON_ROOT)
  set(MMDM_PYTHON_ROOT "${Python3_ROOT_DIR}")
endif()
if(NOT MMDM_PYTHON_ROOT OR NOT IS_DIRECTORY "${MMDM_PYTHON_ROOT}")
  message(FATAL_ERROR
    "需要 MMDM_PYTHON_ROOT（Python 安装前缀，用作解释器 home）。tools/build.bat 会传，或自己 -DMMDM_PYTHON_ROOT=...")
endif()
mmdm_apply_baked_python_home(mmdm)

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
