add_library(mmdm_operators STATIC
  registry.cpp
  version_operator.cpp
  physics_selftest_operator.cpp
  # 摘要算子：它的作用域取值表（content_digest.cpp）与它自己（content_digest_operator.cpp）
  # 都住在这里 —— 会话上那些动作的声明表与 gui 的实现读的是同一份符号（见 content_digest.h）。
  content_digest.cpp
  content_digest_operator.cpp
  # 会话状态那一份的**有类型的来源**（结构 + 声明表 + 唯一那个序列化点）。住这里而不是前端那一侧：
  # 它说的是会话的形状，而算子层持有会话与全部实现；前端（含不链 Qt 的 mmdm.exe 那一侧）都是读者。
  session_state.cpp
  # 会话上那些动作与四条点名读数的**唯一**声明表 + 照它注册的那些算子（一条动作一个算子）；
  # 机读出口报的名字与那一句话也出自它。住前端那一侧就是让一个前端拥有所有人共用的形状。
  session_decls.cpp
  # 本模块的算子清单（version / physics_selftest / content_digest）：组合根照它装一次。
  operator_list.cpp
)

mmdm_apply_common_settings(mmdm_operators)

target_include_directories(mmdm_operators PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_compile_definitions(mmdm_operators PRIVATE MMDM_VERSION="${PROJECT_VERSION}")

# physics_selftest 现在会解析 --profile（常量与 profile 不一致时点名拒绝）：那一份解析器
# （resolve_physics_profile）住在 mmdm_physics，所以这一条边是必需的。它不引入环：
# mmdm_physics -> {mmdm_core, mmdm_io, bullet276}，没有一条指回 mmdm_operators。
# 声明表里那几个**闭集**的合法取值拼自各自唯一那一份符号：七个姿态分量名住在 mmdm_eval
# （eval/pose_components.h），所以这一条边是必需的。它不引入环：mmdm_eval 只 include 算子层的
# 头文件（不链它），没有一条边指回 mmdm_operators。
target_link_libraries(mmdm_operators PUBLIC bullet276 mmdm_core mmdm_physics mmdm_eval)

# 票 02 的器械（tests/test_123_session_state_shape.cpp）：会话状态那一份的**形状** —— 它把几份填好的
# 结构喂给那个唯一序列化点，把文本原样打出来，判据按声明表逐格对账。它只链算子层（不链 Qt）：
# "这份形状住在算子层那一侧"因此是链接期说了算的，不是靠纪律。
add_executable(session_state_shape_test "${CMAKE_SOURCE_DIR}/tests/test_123_session_state_shape.cpp")
mmdm_apply_common_settings(session_state_shape_test)
target_link_libraries(session_state_shape_test PRIVATE mmdm_operators mmdm_io)

#   mmdm_session 在那条链接行里（票 03）：这份器械是用来对账**产品注册表**的那一份声明
#   （tests/test_84_api_json_exit.py 的两向对账里，"哪些入口是内部的"那一侧读的就是它）。会话库里
#   今天有一条内部算子（beat_schedule，纯算式、不需要会话），它一注册，这个器械看不见它就是
#   "另一份注册表" —— 那一侧的对账会指着两份不同的世界说同一条话。库图里没有环（mmdm_session 链
#   mmdm_operators，没有一条边指回来）。
add_executable(motion_edit_invoke_identity_test "${CMAKE_SOURCE_DIR}/tests/test_32_invoke_identity.cpp")
mmdm_apply_common_settings(motion_edit_invoke_identity_test)
set(MMDM_T32_IDENTITY_LIBS mmdm_operators mmdm_eval mmdm_session)
target_link_libraries(motion_edit_invoke_identity_test PRIVATE ${MMDM_T32_IDENTITY_LIBS})
if(MSVC)
  foreach(lib IN LISTS MMDM_T32_IDENTITY_LIBS)
    target_link_options(motion_edit_invoke_identity_test PRIVATE "/WHOLEARCHIVE:$<TARGET_FILE:${lib}>")
  endforeach()
endif()

# 为什么不是加一个 *_test.exe：tests/run_all.py 的 SOURCE_DIR_OWNERS 要求每个
# build/*.exe 都在那张表里登记，而 ik_takeover_probe 住在已经登记过的
# mmdm.exe 的构建图里 —— 不新增二进制、也就不必改那份登记表。

# 票 01 的器械（tests/test_122_operator_answer_carries_data.cpp）：它自己 owning 三条"答案带不带
# 数据那一半"的算子，并把那三个交付点各真的驱动一次 —— 注册表上的声明、--api-json 的逐算子那一格、
# 以及 Python 出口（真解释器跑出来的一份 dict）。所以它要**照着 mmdm.exe 的配方**链前端那几个源
# 文件与 Python 本身（见 src/cli/CMakeLists.txt），不是第二套配方：同一批 embedded_python 那几个
# 文件、同一份 api_json.cpp、同一份"这个前端组合进来的界面层那一半"（它没有界面层，与 mmdm.exe 一样给
# 空的那一份），于是判据驱动的是产品里那一条路。
# 为什么这条器械值得一个自己的二进制：它 owning 的算子**不在**产品注册表里（票 01 是"先扩"，
# 今天没有一条产品算子该带数据），而注册进产品会让四类前端的结论各变一行。
#   mmdm_session 显式在那条链接行里（它是靠 mmdm_control 顺带进来的，而不是整档进来的：静态链接
#   只抽"被别人引到"的那些 obj，而一条只靠静态初始化注册自己的算子不在其中）。今天会话库里
#   住着一条内部算子（beat_schedule），它声明了答案的数据那一半 —— 这个器械要"与产品注册表
#   逐名对账"，看不见它那一侧的对账就指着两份不同的世界说同一条话。
get_property(MMDM_MODULE_LIBS GLOBAL PROPERTY MMDM_MODULE_LIBS)
set(MMDM_T122_LIBS mmdm_operators ${MMDM_MODULE_LIBS} mmdm_session)
add_executable(operator_answer_carries_data_test
  "${CMAKE_SOURCE_DIR}/tests/test_122_operator_answer_carries_data.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/embedded_python.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/embedded_python_module.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/embedded_python_host.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/api_json.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/control_port_interface.cpp")
mmdm_apply_common_settings(operator_answer_carries_data_test)
target_compile_definitions(operator_answer_carries_data_test PRIVATE MMDM_VERSION="${PROJECT_VERSION}")
target_link_libraries(operator_answer_carries_data_test PRIVATE ${MMDM_T122_LIBS})
if(MSVC)
  foreach(lib IN LISTS MMDM_T122_LIBS)
    target_link_options(operator_answer_carries_data_test PRIVATE "/WHOLEARCHIVE:$<TARGET_FILE:${lib}>")
  endforeach()
endif()

find_package(Python3 COMPONENTS Development REQUIRED)
target_link_libraries(operator_answer_carries_data_test PRIVATE Python3::Python)
if(NOT MMDM_PYTHON_ROOT)
  set(MMDM_PYTHON_ROOT "${Python3_ROOT_DIR}")
endif()
if(NOT MMDM_PYTHON_ROOT OR NOT IS_DIRECTORY "${MMDM_PYTHON_ROOT}")
  message(FATAL_ERROR
    "需要 MMDM_PYTHON_ROOT（Python 安装前缀，用作解释器 home）。tools/build.bat 会传，或自己 -DMMDM_PYTHON_ROOT=...")
endif()
mmdm_apply_baked_python_home(operator_answer_carries_data_test)
if(WIN32)
  file(GLOB MMDM_T122_PYTHON_DLLS "${MMDM_PYTHON_ROOT}/python3*.dll" "${MMDM_PYTHON_ROOT}/DLLs/python3*.dll")
  foreach(dll IN LISTS MMDM_T122_PYTHON_DLLS)
    add_custom_command(TARGET operator_answer_carries_data_test POST_BUILD
      COMMAND ${CMAKE_COMMAND} -E copy_if_different "${dll}"
              "$<TARGET_FILE_DIR:operator_answer_carries_data_test>"
      COMMENT "copy ${dll} next to operator_answer_carries_data_test.exe")
  endforeach()
endif()
