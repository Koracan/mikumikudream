add_library(mmdm_operators STATIC
  camera_edit.cpp
  camera_key_edit.cpp
  collapse_controllers.cpp
  content_digest_operator.cpp
  derived_store_operator.cpp
  edit_actions.cpp
  gizmo_actions.cpp
  ik_takeover_operator.cpp
  motion_edit_operator.cpp
  operator_list.cpp
  phases_operator.cpp
  reading_operators.cpp
  registry.cpp
  row_model_operator.cpp
  session_actions.cpp
  session_decls.cpp
  session_open_operator.cpp
  session_operator_list.cpp
  session_rows.cpp
  the_readings.cpp
  world_diagnostics_operator.cpp
)

mmdm_apply_common_settings(mmdm_operators)

target_include_directories(mmdm_operators PUBLIC "${CMAKE_SOURCE_DIR}/src")

#   算子层是一层：声明、注册表、口与全部实现住在这一个目标里，不按它原来住在求值层还是会话层分家。
#   它不进产品模块表：这一份由组合根显式链一次，两个宿主与三个器械都从那一处拿到整份算子表。
#   每一条边为什么必须在：
#   mmdm_session 会话那几份实现读写会话与借条（声明表与它指着的实现就在这一个目标里）；
#   mmdm_core 编辑数据、值、帧号与 log_line 都住内核；
#   mmdm_eval 镜头键与动作那八条要的采样、IK 与写门；
#   mmdm_io 答案里的 JSON 文本由 io 写，镜头键那一族读的就是它。
target_link_libraries(mmdm_operators PUBLIC
  mmdm_session
  mmdm_core
  mmdm_eval
  mmdm_io
)
