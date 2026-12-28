function(mmdm_attach_cli11 target)
  target_sources(${target} PRIVATE
    FILE_SET CXX_MODULES BASE_DIRS "${CMAKE_SOURCE_DIR}/third_party/cli11/src/modules"
      FILES "${CMAKE_SOURCE_DIR}/third_party/cli11/src/modules/CLI11.cppm"
  )
  set_property(SOURCE "${CMAKE_SOURCE_DIR}/third_party/cli11/src/modules/CLI11.cppm"
    TARGET_DIRECTORY ${target} PROPERTY SKIP_PRECOMPILE_HEADERS ON)
  target_sources(${target} PRIVATE "${CMAKE_SOURCE_DIR}/third_party/cli11/src/Precompile.cpp")
  target_include_directories(${target} SYSTEM PRIVATE "${CMAKE_SOURCE_DIR}/third_party/cli11/include")
  target_compile_definitions(${target} PRIVATE CLI11_COMPILE)
  if(WIN32)
    target_link_libraries(${target} PRIVATE shell32)
  endif()
endfunction()
