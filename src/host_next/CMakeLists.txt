file(GLOB MMDM_HOST_NEXT_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

#   这个 Python 宿主不在这一层的库里：没有 Python 的前端一个字节都不该带上它，而它的文件放在这里是因为"一段脚本骑在
#   谁身上"由这一层说。同一个目录，另一个 target —— 于是 lua 那个链接行由链它的前端决定。
list(FILTER MMDM_HOST_NEXT_SOURCES EXCLUDE REGEX "python_")

add_library(mmdm_host_next STATIC ${MMDM_HOST_NEXT_SOURCES})

mmdm_apply_common_settings(mmdm_host_next)

target_include_directories(mmdm_host_next PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_host_next PUBLIC
  mmdm_operators_next
  mmdm_session_next
  mmdm_operators
  mmdm_session
)

if(WIN32)
  target_link_libraries(mmdm_host_next PUBLIC ws2_32)
endif()

find_package(Python3 COMPONENTS Development REQUIRED)

#   一段脚本的解释器、它的名空间与它 import 的那个模块：解释器、捕获、结果格、解释器打断、入口表与拒绝表都在这一份里。
#   前端不链它就没有 Python，链它的就有同一份行为 —— 两枚前端因此共用一个模块，没有第二份表。
add_library(mmdm_python_host STATIC
  "${CMAKE_CURRENT_SOURCE_DIR}/python_script.cpp"
  "${CMAKE_CURRENT_SOURCE_DIR}/python_host.cpp"
  "${CMAKE_CURRENT_SOURCE_DIR}/python_module.cpp"
)

mmdm_apply_common_settings(mmdm_python_host)

target_include_directories(mmdm_python_host PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_python_host PUBLIC
  Python3::Python
  mmdm_runtime
  mmdm_io
  mmdm_core
  mmdm_operators_next
)

#   宿主那一层借 Python 只有一处：一段脚本是这一跑自己的事，而"这一段跑在哪一份会话上"由这一层的宿主说。
target_link_libraries(mmdm_host_next PUBLIC mmdm_python_host)

mmdm_register_module(host_next)

#   影子树跑一次的器械：一支 exe 链新层这三个目标。它写在这一层的 CMakeLists 里，因为顶层最后才加进来这一层
#   ——写在下面那两层时 mmdm_host_next 还不是一个 target。它不是一条层边：没有任何层链这支 exe。
file(GLOB MMDM_PROBE_SOURCES CONFIGURE_DEPENDS "${CMAKE_SOURCE_DIR}/tests/probes/*.cpp")

add_executable(shadow_tree_runs
  "${CMAKE_SOURCE_DIR}/tests/the_shadow_tree_runs.cpp"
  ${MMDM_PROBE_SOURCES}
)
mmdm_apply_common_settings(shadow_tree_runs)
target_link_libraries(shadow_tree_runs PRIVATE
  mmdm_host_next
  mmdm_operators_next
  mmdm_session_next
)
