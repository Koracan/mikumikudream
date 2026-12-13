file(GLOB MMDM_HOST_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

# python_*.cpp 不进 mmdm_host：没有 Python 的前端一个字节都不该带上它。
list(FILTER MMDM_HOST_SOURCES EXCLUDE REGEX "python_")

add_library(mmdm_host STATIC ${MMDM_HOST_SOURCES})

mmdm_apply_common_settings(mmdm_host)

target_include_directories(mmdm_host PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_host PRIVATE mmdm_version)

target_link_libraries(mmdm_host PUBLIC
  mmdm_operators
  mmdm_session
)

if(WIN32)
  target_link_libraries(mmdm_host PUBLIC ws2_32)
endif()

mmdm_find_python3()

# 解释器与名空间只这一份，两枚前端共用。
add_library(mmdm_python_host STATIC
  "${CMAKE_CURRENT_SOURCE_DIR}/python_script.cpp"
  "${CMAKE_CURRENT_SOURCE_DIR}/python_script_result.cpp"
  "${CMAKE_CURRENT_SOURCE_DIR}/python_host.cpp"
  "${CMAKE_CURRENT_SOURCE_DIR}/python_module.cpp"
  "${CMAKE_CURRENT_SOURCE_DIR}/python_ops_module.cpp"
  "${CMAKE_CURRENT_SOURCE_DIR}/python_ops_source.cpp"
  "${CMAKE_CURRENT_SOURCE_DIR}/python_params.cpp"
  "${CMAKE_CURRENT_SOURCE_DIR}/data_sink_python.cpp"
)

mmdm_apply_common_settings(mmdm_python_host)

target_include_directories(mmdm_python_host PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_python_host PUBLIC
  Python3::Python
  mmdm_runtime
  mmdm_io
  mmdm_core
  mmdm_operators
)

target_link_libraries(mmdm_host PUBLIC mmdm_python_host)
