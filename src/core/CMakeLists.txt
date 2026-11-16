file(GLOB MMDM_CORE_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_core STATIC ${MMDM_CORE_SOURCES})

mmdm_apply_common_settings(mmdm_core)

target_include_directories(mmdm_core PUBLIC "${CMAKE_SOURCE_DIR}/src")

#   身份由 vendored BLAKE3 算（src/core/merkle.cpp 是它唯一的调用口）；内容摘要仍是 core/sha256.cpp 自己的 SHA-256。
target_link_libraries(mmdm_core PUBLIC blake3)
