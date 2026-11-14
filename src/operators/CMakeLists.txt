file(GLOB MMDM_OPERATORS_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_operators STATIC ${MMDM_OPERATORS_SOURCES})

mmdm_apply_common_settings(mmdm_operators)

target_include_directories(mmdm_operators PUBLIC "${CMAKE_SOURCE_DIR}/src")

#   内核这一条边是两条：答案里的日志行与开关常量、参数类型名都由内核说；上面再没有别的层。
#   烘焙那一条边是 export_baked_vmd 要的：烘焙那一台机器住在那个库里。
#   fixtures 这一条边是生成样本那一条调用要的：规格文本的解析住在那个库里，新树借它的解析、自己写编排。
target_link_libraries(mmdm_operators PUBLIC
  mmdm_session
  mmdm_core
  mmdm_bake
  mmdm_fixtures
)
