file(GLOB MMDM_OPERATORS_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")
file(GLOB MMDM_OPERATORS_MODULES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cppm")
file(GLOB MMDM_OPERATORS_INCLUDES CONFIGURE_DEPENDS
  "${CMAKE_CURRENT_SOURCE_DIR}/*.inc"
  "${CMAKE_CURRENT_SOURCE_DIR}/catalog/*.inc")

add_library(mmdm_operators STATIC ${MMDM_OPERATORS_SOURCES})

mmdm_add_modules(mmdm_operators PUBLIC ${MMDM_OPERATORS_MODULES}
  EXTRA_EMBED ${MMDM_OPERATORS_INCLUDES})

mmdm_apply_common_settings(mmdm_operators)

target_include_directories(mmdm_operators PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_operators PUBLIC
  mmdm_session
  mmdm_core
  mmdm_bake
  mmdm_fixtures
  mmdm_format
)
