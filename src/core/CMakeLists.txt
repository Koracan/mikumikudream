file(GLOB MMDM_CORE_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_core STATIC ${MMDM_CORE_SOURCES})

mmdm_apply_common_settings(mmdm_core)

target_include_directories(mmdm_core PUBLIC "${CMAKE_SOURCE_DIR}/src")

#   身份由 vendored BLAKE3 算（src/core/merkle.cpp 是它唯一的调用口）；内容摘要仍是 core/sha256.cpp 自己的 SHA-256。
target_link_libraries(mmdm_core PUBLIC blake3)

#   两个内核的一致性在这里判（tests/test_79_hash_kernels.cpp）：SHA-256 的加速那条与 portable 那条各算各的，
#   编译器看不见它们是否一致；同一枚器械也把 vendored BLAKE3 对着上游公布的向量跑一遍。
add_executable(hash_kernels_test "${CMAKE_SOURCE_DIR}/tests/test_79_hash_kernels.cpp")
mmdm_apply_common_settings(hash_kernels_test)
target_link_libraries(hash_kernels_test PRIVATE mmdm_core)
