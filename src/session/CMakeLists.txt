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

# 内部头的守卫（票 08）：本目录那些 *_internal.h 只在**这个 target 自己编译时**才认字
# （${CMAKE_CURRENT_SOURCE_DIR}/*_internal.h 里那一段 #if !defined(MMDM_SESSION_LIBRARY)）。
# 形状与上面那一格相同：PRIVATE —— 它不进任何 include 这一层的翻译单元，于是"谁能 include 内部头"
# 由链接图与那一行编译命令行一起说，不由注释说。判据是 tests/test_144_the_internal_headers_are_guarded.py
# （它从 build/compile_commands.json 读这一行，逐条查"会话库自己的 TU 都带它、别人都不带"）。
target_compile_definitions(mmdm_session PRIVATE MMDM_SESSION_LIBRARY)

# 会话实现要用到的东西：算子 API（mmdm_operators，那个叶子库：注册表、算子声明、那几句唯一的拒绝
# 文案）、场景与求值（core / eval / physics）、资产读写与 JSON（io）、摘要与那份 profile 来源摘要（report）。
# 这一条边不引入环：上面每一个库都不 include 本目录的头，而且**没有一条边指回来** —— 于是"命令行那个
# 程序的构建图里没有一格 src/gui"这条既有判据照样成立。
#
# 票 04：会话状态那一份有类型的来源与它唯一的序列化点（session_state.*）、会话上那些动作的唯一声明表
# （session_decls.*）与摘要算子的作用域表（content_digest.*）从算子层搬到**这里**：它们的读者是本库自己
# 与界面层，而"算子层持有会话"这句话在库图里站不住（算子 API 不认识会话）。会话库因此只链算子 API，
# 不链任何一个装着算子实现的库 —— 今天也没有那样一个库了：每个实现都在拥有它的模块里。
#   票 03 起还链 mmdm_cpu_render：这一跑用哪个渲染器那一格落下去之前要问"这一版兑现得了吗 / 它此刻
#   起得来吗"，而这件事的唯一答复是那张渲染器表（cpu_render/renderer_registry.h）。会话问的是**名字**，
#   不是像素 —— 它一个字节的光栅化代码都不碰，方向也不成环（cpu_render 是叶子，它不认识会话）。
target_link_libraries(mmdm_session PUBLIC mmdm_operators mmdm_core mmdm_io mmdm_eval mmdm_physics mmdm_report
  mmdm_cpu_render)

mmdm_register_module(session)
