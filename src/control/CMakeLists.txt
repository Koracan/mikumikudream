file(GLOB MMDM_CONTROL_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_control STATIC ${MMDM_CONTROL_SOURCES})

mmdm_apply_common_settings(mmdm_control)

target_include_directories(mmdm_control PUBLIC "${CMAKE_SOURCE_DIR}/src")

# 票 02：下面这两条边是端口核心搬进来之后按事实补的 ——
#   * mmdm_operators：那条派发用的是同一条算子入口（Registry / call_operator），与命令行同一个函数；
#   * mmdm_session：宿主持有的那一份活会话（AppSession、时间轴与撤销栈、分相读数）就在那里。
# 它们不引入环：上面每一个库都不 include 本目录的头 —— "端口可以不装会话、会话可以没有端口"
# 这两句话因此仍由库图说得清。那三条限额的 JSON 形态走 json::integer（mmdm_io）。
target_link_libraries(mmdm_control PUBLIC mmdm_io mmdm_operators mmdm_session)

# 线那一侧（票 02 从 gui/control_port.cpp 搬进来的监听 / accept / 收 / 发）用的是 winsock2：
# 它是**系统**库，不进包（不是一份新的运行库）。这条边原来挂在 mmdm_gui 上，现在跟着那些调用搬到这里
# （谁用了才谁链；窗口那一半已经一个 socket 调用都没有了）。
if(WIN32)
  target_link_libraries(mmdm_control PUBLIC ws2_32)
endif()

mmdm_register_module(control)
