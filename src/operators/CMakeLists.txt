add_library(mmdm_operators STATIC
  registry.cpp
  version_operator.cpp
  physics_selftest_operator.cpp
)

mmdm_apply_common_settings(mmdm_operators)

target_include_directories(mmdm_operators PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_compile_definitions(mmdm_operators PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

target_link_libraries(mmdm_operators PUBLIC bullet276 mmdm_core)

add_executable(motion_edit_invoke_identity_test "${CMAKE_SOURCE_DIR}/tests/test_32_invoke_identity.cpp")
mmdm_apply_common_settings(motion_edit_invoke_identity_test)
set(MMDM_T32_IDENTITY_LIBS mmdm_operators mmdm_eval)
target_link_libraries(motion_edit_invoke_identity_test PRIVATE ${MMDM_T32_IDENTITY_LIBS})
if(MSVC)
  foreach(lib IN LISTS MMDM_T32_IDENTITY_LIBS)
    target_link_options(motion_edit_invoke_identity_test PRIVATE "/WHOLEARCHIVE:$<TARGET_FILE:${lib}>")
  endforeach()
endif()

# 为什么不是加一个 *_test.exe：tests/run_all.py 的 SOURCE_DIR_OWNERS 要求每个
# build/*.exe 都在那张表里登记，而 ik_takeover_probe 住在已经登记过的
# mmdm.exe 的构建图里 —— 不新增二进制、也就不必改那份登记表。
