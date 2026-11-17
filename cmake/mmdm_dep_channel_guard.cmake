# cl 的平台模块本来就把依赖通道设成 msvc；这个变量是注入真的跑过的唯一证据。
if(NOT MMDM_DEP_CHANNEL_INJECTED)
  message(FATAL_ERROR
    "dependency channel: cmake/mmdm_dep_channel.cmake did not run through CMAKE_PROJECT_INCLUDE "
    "(CMAKE_PROJECT_INCLUDE points elsewhere, or the hook was moved out of the configure that "
    "sets it); the compile rule would silently fall back to depfiles")
endif()
