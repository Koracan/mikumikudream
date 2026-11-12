file(GLOB MMDM_OPERATORS_NEXT_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_operators_next STATIC ${MMDM_OPERATORS_NEXT_SOURCES})

mmdm_apply_common_settings(mmdm_operators_next)

target_include_directories(mmdm_operators_next PUBLIC "${CMAKE_SOURCE_DIR}/src")

#   内核这一条边是两条：答案里的日志行与开关常量、参数类型名都由内核说；上面再没有别的层。
#   读数借来的那些型（AppState、会话状态那几格、解析过的资产、帧记事本的记名、物理档）的家今天是旧的会话库：
#   借它，不抄第二份同名类型。三份值搬进新会话层、机器搬进这一层之后，这条边自然消失。
target_link_libraries(mmdm_operators_next PUBLIC
  mmdm_session_next
  mmdm_core
  mmdm_session
)
