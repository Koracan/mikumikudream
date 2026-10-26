file(GLOB MMDM_FIXTURES_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")
file(GLOB MMDM_FIXTURES_DSL_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/dsl/*.cpp")

add_library(mmdm_fixtures STATIC ${MMDM_FIXTURES_SOURCES} ${MMDM_FIXTURES_DSL_SOURCES})

mmdm_apply_common_settings(mmdm_fixtures)

target_include_directories(mmdm_fixtures PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_fixtures PUBLIC mmdm_io mmdm_operators)

set_property(GLOBAL APPEND PROPERTY MMDM_MODULE_LIBS mmdm_fixtures)

# generate_fixtures 写 README.md 时从模板缝表格进去；模板是人工维护的资产（在 src/ 之外），
# 构建把它拷到 exe 旁边，与 i18n/catalog.tsv 同一形状。
set(MMDM_FIXTURE_README_TEMPLATE "${CMAKE_SOURCE_DIR}/assets/fixtures/README.template.md")
if(CMAKE_RUNTIME_OUTPUT_DIRECTORY)
  set(MMDM_FIXTURE_README_DEPLOYED "${CMAKE_RUNTIME_OUTPUT_DIRECTORY}/fixtures/README.template.md")
else()
  set(MMDM_FIXTURE_README_DEPLOYED "${CMAKE_BINARY_DIR}/fixtures/README.template.md")
endif()
add_custom_command(
  OUTPUT "${MMDM_FIXTURE_README_DEPLOYED}"
  COMMAND ${CMAKE_COMMAND} -E copy_if_different "${MMDM_FIXTURE_README_TEMPLATE}" "${MMDM_FIXTURE_README_DEPLOYED}"
  DEPENDS "${MMDM_FIXTURE_README_TEMPLATE}"
  COMMENT "copy assets/fixtures/README.template.md next to the executables")
add_custom_target(mmdm_fixtures_readme_template ALL DEPENDS "${MMDM_FIXTURE_README_DEPLOYED}")
add_dependencies(mmdm_fixtures mmdm_fixtures_readme_template)
