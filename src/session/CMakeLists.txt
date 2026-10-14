#   票 01（clihost）：会话实现住这里 —— 一个**不链 Qt** 的库。
#
#   为什么单独一个库、而不是并进 mmdm_operators 或端口那个模块（ADR-0042）：分层不依赖由**库图**说，
#   而"端口可以不装会话 / 会话可以没有端口"这两句只有两个库能同时说清。库里那些东西是会话实现：
#   会话本体、撤销、选择、编辑数据摘要、会话账，连同它们真正依赖的那些 Qt 无关的头（时间轴、
#   写回缝、选择与编辑相机、会话相机、工程文件、视口那一批字节的装配）。
#
#   边界（判据是"库里没有 Qt"）：
#   * 本目录里每个 TU 都不 include 任何 Qt 头，也不 include 界面层（src/gui/）的头 —— 界面层那几样
#     读数与"问人"那一半由**宿主**在构造会话时交进来（HostFacts，见 src/session/app_session.h）；
#   * 界面层那一半（视口控件、面板、菜单、截图、活控件读数、真对话框、i18n 目录、CLI 入口表、
#     窗口探针）留在 src/gui/。
file(GLOB MMDM_SESSION_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_session STATIC ${MMDM_SESSION_SOURCES})

mmdm_apply_common_settings(mmdm_session)

target_include_directories(mmdm_session PUBLIC "${CMAKE_SOURCE_DIR}/src")

# "关于"框那一行报的版本与 --version / manifest 是同一个 MMDM_VERSION（照 mmdm_operators 的既有做法）。
target_compile_definitions(mmdm_session PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

# 会话实现要用到的东西：算子表与声明表（mmdm_operators）、场景与求值（core / eval / physics）、
# 资产读写与 JSON（io）、摘要与那份 profile 来源摘要（report）。这一条边不引入环：上面每一个库
# 都不 include 本目录的头 —— 于是"命令行那个程序的构建图里没有一格 src/gui"这条既有判据照样成立。
target_link_libraries(mmdm_session PUBLIC mmdm_operators mmdm_core mmdm_io mmdm_eval mmdm_physics mmdm_report)

mmdm_register_module(session)
