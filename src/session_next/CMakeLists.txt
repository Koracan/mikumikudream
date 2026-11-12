file(GLOB MMDM_SESSION_NEXT_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_session_next STATIC ${MMDM_SESSION_NEXT_SOURCES})

mmdm_apply_common_settings(mmdm_session_next)

target_include_directories(mmdm_session_next PUBLIC "${CMAKE_SOURCE_DIR}/src")

#   编辑数据、视图与编辑史各只有一处家，那一处今天是会话层：新会话层借过来用，不抄第二份。
target_link_libraries(mmdm_session_next PUBLIC mmdm_core mmdm_session)
