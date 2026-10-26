file(GLOB MMDM_FIXTURES_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")
file(GLOB MMDM_FIXTURES_DSL_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/dsl/*.cpp")

add_library(mmdm_fixtures STATIC ${MMDM_FIXTURES_SOURCES} ${MMDM_FIXTURES_DSL_SOURCES})

mmdm_apply_common_settings(mmdm_fixtures)

target_include_directories(mmdm_fixtures PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_fixtures PUBLIC mmdm_io mmdm_operators)

set_property(GLOBAL APPEND PROPERTY MMDM_MODULE_LIBS mmdm_fixtures)
