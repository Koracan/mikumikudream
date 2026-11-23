file(GLOB MMDM_OPERATORS_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_operators STATIC ${MMDM_OPERATORS_SOURCES})

mmdm_apply_common_settings(mmdm_operators)

target_include_directories(mmdm_operators PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_operators PUBLIC
  mmdm_session
  mmdm_core
  mmdm_bake
  mmdm_fixtures
  mmdm_format
)
