# 01 依赖通道的证人：cmake/mmdm_dep_channel.cmake 只由 project() 的 CMAKE_PROJECT_INCLUDE 包含，
# 被指到一个空文件（或什么都不做的文件）时它一句都不会跑。而 cl 的平台模块本来就把格式设成 msvc、
# flags 设成 /showIncludes —— 只看变量值分辨不出"注入生效"与"注入根本不存在"，所以这里查的是只有
# 那一段会留下的一件事实。缺失即 configure 失败，不许构建成功而缓存悄悄归零。
if(NOT MMDM_DEP_CHANNEL_INJECTED)
  message(FATAL_ERROR
    "dependency channel: cmake/mmdm_dep_channel.cmake did not run through CMAKE_PROJECT_INCLUDE "
    "(CMAKE_PROJECT_INCLUDE points elsewhere, or the hook was moved out of the configure that "
    "sets it); the compile rule would silently fall back to depfiles")
endif()
