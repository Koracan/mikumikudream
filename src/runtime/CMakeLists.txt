# 票 01：运行期相对 exe 定位 CPython 运行时（唯一实现）。
#
# 为什么单独一个模块目录：这份解析要同时喂给 mmdm.exe（CLI）与 mmdm_gui.exe（GUI）——
# 两份各写一份"找 exe 旁边的 python/"就是本仓库反复点名的那个坑（"同一件事有八份实现"）。
# 于是它进本表（tests/run_all.py 的 SOURCE_DIR_OWNERS），由 census 用例逼着做这个决定。
file(GLOB MMDM_RUNTIME_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_runtime STATIC ${MMDM_RUNTIME_SOURCES})

mmdm_apply_common_settings(mmdm_runtime)

target_include_directories(mmdm_runtime PUBLIC "${CMAKE_SOURCE_DIR}/src")
target_link_libraries(mmdm_runtime PUBLIC mmdm_core)

mmdm_register_module(runtime)

# 编译期的家目录（回退路径 + ABI 对账的期望值都取自它）。为什么由 cmake/mmdm_python.cmake 给：
# 那个文件是 pin 契约的接入点（configure 阶段就校验过 MMDM_PYTHON_ROOT），
# 值只有一处来源；本文件不自己抄一份。
mmdm_apply_baked_python_home(mmdm_runtime)