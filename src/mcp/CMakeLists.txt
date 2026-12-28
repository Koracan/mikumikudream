add_executable(mmdm_mcp
  "${CMAKE_CURRENT_SOURCE_DIR}/main.cpp"
  "${CMAKE_SOURCE_DIR}/src/runtime/data_dirs.cpp"
  "${CMAKE_SOURCE_DIR}/src/io/json_reader.cpp"
  "${CMAKE_SOURCE_DIR}/src/core/text.cpp"
  "${CMAKE_SOURCE_DIR}/src/core/app_paths.cpp")
mmdm_attach_clifront(mmdm_mcp)
mmdm_add_modules(mmdm_mcp PRIVATE
  "${CMAKE_SOURCE_DIR}/src/core/types.cppm"
  "${CMAKE_SOURCE_DIR}/src/core/text.cppm"
  "${CMAKE_SOURCE_DIR}/src/io/json.cppm"
  "${CMAKE_SOURCE_DIR}/src/runtime/runtime.cppm")
set_target_properties(mmdm_mcp PROPERTIES
  OUTPUT_NAME "mmdm-mcp"
  RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/mcp")
mmdm_apply_common_settings(mmdm_mcp)

# mcp 在 mcp/ 子目录里运行，Windows 加载器不会去上一级找包根的 vcruntime/msvcp；
# 这个 target 只编 std 子集并静态链接 CRT，包里因此只有包根那一份运行库。
if(WIN32)
  set_property(TARGET mmdm_mcp PROPERTY MSVC_RUNTIME_LIBRARY "")
  target_compile_options(mmdm_mcp PRIVATE -fms-runtime-lib=static)
endif()

target_include_directories(mmdm_mcp PRIVATE "${CMAKE_SOURCE_DIR}/src")
if(WIN32)
  target_link_libraries(mmdm_mcp PRIVATE ws2_32)
endif()
