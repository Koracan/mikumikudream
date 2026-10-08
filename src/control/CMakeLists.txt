file(GLOB MMDM_CONTROL_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_control STATIC ${MMDM_CONTROL_SOURCES})

mmdm_apply_common_settings(mmdm_control)

target_include_directories(mmdm_control PUBLIC "${CMAKE_SOURCE_DIR}/src")

# 那三条限额的 JSON 形态走 json::integer —— 端口文件与 status 响应里印的就是这一段字节。
target_link_libraries(mmdm_control PUBLIC mmdm_io)

mmdm_register_module(control)
