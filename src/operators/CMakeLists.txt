#   算子 API 那个**叶子库**（票 04）：算子声明（Operator / OperatorParam / 可见性 / 上下文那几位 /
#   执行路径）、注册表、退出码那一份映射、那几句唯一的拒绝文案，以及一次调用的入口（call_operator 那一族）。
#
#   它一个实现库都不链 —— 这是这个库的**形状**，不是一句纪律：链接行里只有 mmdm_core，因为它要的
#   只有 core 那一侧的两样东西（registry.cpp 用 core/switch.h 的唯一那份拼法表，interaction_context.h
#   把 core/scene.h 里的 Scene **借**进上下文）。求值 / 会话 / 烘焙 / 导出 / 物理 / 报告 / fixtures
#   一格都不许出现在这一行，也不许出现在它的构建输入里（`ninja -t inputs`）—— 于是"算子 API 不认识
#   任何实现"由链接期说了算，判据 tests/test_143_the_operator_api_is_a_leaf.py 从这里读。
#
#   反过来那一半同样由链接行说：每一个实现库都链它（见各自那一份 CMakeLists），于是"谁依赖算子 API"
#   在库图里是**画得出来**的一条边，而不是只到最终链接时才靠符号凑齐的巧合。
add_library(mmdm_operators STATIC
  registry.cpp
)

mmdm_apply_common_settings(mmdm_operators)

target_include_directories(mmdm_operators PUBLIC "${CMAKE_SOURCE_DIR}/src")

target_link_libraries(mmdm_operators PUBLIC mmdm_core)

# ---- 本票搬走的东西（票面 "搬了哪些文件"）：这里只留 API ----
#   version_operator.cpp / operator_list.cpp -> src/runtime（这一份安装自己是什么样：版本 / 编译器 /
#   Bullet，与数据根、Python 家目录同住一个模块）
#   physics_selftest_operator.cpp            -> src/physics（它解析 profile 用的解析器就在那里）
#   content_digest* / session_decls* / session_state* -> src/session（它们说的是**会话**：摘要算子的
#     三个作用域、会话上那一族动作的唯一声明表、会话状态那一份有类型的来源与它唯一的序列化点。
#     读它们的是会话库自己与界面层，而"算子层持有会话与全部实现"这个说法在库图里站不住 ——
#     会话库链算子 API，不链**装着算子实现的库**，因为今天已经没有那样一个库了）

# 票 02 的器械（tests/test_123_session_state_shape.cpp）：会话状态那一份的**形状** —— 它把几份填好的
# 结构喂给那个唯一序列化点，把文本原样打出来，判据按声明表逐格对账。它链会话库（一个不链 Qt 的库）：
# "这份形状住在一个不链 Qt 的库里、命令行那一侧读得到"因此是链接期说了算的，不是靠纪律。
add_executable(session_state_shape_test "${CMAKE_SOURCE_DIR}/tests/test_123_session_state_shape.cpp")
mmdm_apply_common_settings(session_state_shape_test)
target_link_libraries(session_state_shape_test PRIVATE mmdm_session)

# 票 03 的器械（tests/test_32_invoke_identity.cpp）：一个名字两条路产出的动作逐位相同。它要的是
# **完整的产品注册表**（两半按名字在安装期合成），所以它链组合根（mmdm_registration，那一行由
# src/registration/CMakeLists.txt 补上，那时它才被 configure）。
#   源文件里那一份 interface_layer_operators.cpp：这个器械**没有界面层**，与 mmdm.exe 一样交的是
#   空的那一份（组合根引用它，所以每一个链组合根的目标都得拿到恰好一份定义）。
add_executable(motion_edit_invoke_identity_test "${CMAKE_SOURCE_DIR}/tests/test_32_invoke_identity.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_operators.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_renderers.cpp")
mmdm_apply_common_settings(motion_edit_invoke_identity_test)
target_link_libraries(motion_edit_invoke_identity_test PRIVATE mmdm_operators mmdm_eval mmdm_session)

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
#   mmdm_session 显式在那条链接行里：它 owning 的三条算子经注册表被驱动，而注册表那一份由组合根装，
#   会话库里那条内部算子（beat_schedule）也要在这个器械里看得见 —— 与产品注册表逐名对账的判据
#   看不见它那一侧，就指着两份不同的世界说同一条话。
# 票 04：那四圈 /WHOLEARCHIVE 一条都不留（02 已经证明"去掉它们之后快照逐字节相同、四组判据全绿"）
# —— 清单是编译器与链接器必须看见的引用链，注册表不再靠"把整个库都链进来"补齐。
get_property(MMDM_MODULE_LIBS GLOBAL PROPERTY MMDM_MODULE_LIBS)
set(MMDM_T122_LIBS mmdm_operators ${MMDM_MODULE_LIBS} mmdm_session)
add_executable(operator_answer_carries_data_test
  "${CMAKE_SOURCE_DIR}/tests/test_122_operator_answer_carries_data.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/embedded_python.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/embedded_python_module.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/embedded_python_host.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/api_json.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/control_port_interface.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_operators.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_renderers.cpp")
mmdm_apply_common_settings(operator_answer_carries_data_test)
target_compile_definitions(operator_answer_carries_data_test PRIVATE MMDM_VERSION="${PROJECT_VERSION}")
target_link_libraries(operator_answer_carries_data_test PRIVATE ${MMDM_T122_LIBS})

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
