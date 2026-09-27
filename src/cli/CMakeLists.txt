add_executable(mmdm main.cpp)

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
