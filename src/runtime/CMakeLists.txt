file(GLOB MMDM_RUNTIME_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")
file(GLOB MMDM_RUNTIME_MODULES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cppm")

add_library(mmdm_runtime STATIC ${MMDM_RUNTIME_SOURCES})

mmdm_add_modules(mmdm_runtime PUBLIC ${MMDM_RUNTIME_MODULES})

mmdm_apply_common_settings(mmdm_runtime)

target_include_directories(mmdm_runtime PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_runtime PUBLIC mmdm_core bullet276)

target_link_libraries(mmdm_runtime PRIVATE mmdm_version)

if(UNIX)
  target_link_libraries(mmdm_runtime PRIVATE ${CMAKE_DL_LIBS})
endif()

mmdm_apply_baked_python_home(mmdm_runtime)
