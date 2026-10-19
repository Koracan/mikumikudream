#  组合根那一个库：模块表 + 安装入口（见 src/registration/registration.h）。
#
#  它链每一个模块，因为"这张表上有哪几份清单"就是那几条边写下来的事实（其中一份是界面层交进来的
#  那一条：它由每一个前端各定义一次，所以在没有界面层的那几个目标里那份定义是空的）；别的库一条边
#  都不许指向它
#  （实现库不知道注册表长什么样），它也**不**进 MMDM_MODULE_LIBS：那份列表是"产品模块"，而这一层
#  只是把它们装一次。
add_library(mmdm_registration STATIC
  registration.cpp
)

mmdm_apply_common_settings(mmdm_registration)

target_include_directories(mmdm_registration PUBLIC "${CMAKE_SOURCE_DIR}/src")

get_property(MMDM_MODULE_LIBS GLOBAL PROPERTY MMDM_MODULE_LIBS)
# mmdm_operators 就是算子 API 那个叶子库（它自己不装任何算子实现）：写在这里是因为这一层的安装函数
# 收的就是那些声明，而"组合根链算子 API"这一条读起来与别的实现库那一行是同一句话。
target_link_libraries(mmdm_registration PUBLIC mmdm_operators ${MMDM_MODULE_LIBS})

#  要求"完整的产品注册表"的器械：注册只有上面那一处，它们照实链它 —— 于是"注册表里有什么"不再取决
#  于某个库有没有被整档链进来。
target_link_libraries(motion_edit_invoke_identity_test PRIVATE mmdm_registration)
target_link_libraries(operator_answer_carries_data_test PRIVATE mmdm_registration)

#  票 03 的器械（tests/test_142_operators_install.cpp）：安装期那组不变量的**观测面**。
#  为什么目标定义写在这一处、而不是某个模块那一份：它要的就是"装一次"这件事本身，而"装一次"只有
#  组合根会说；器械照实链它，于是它看见的注册表与两个前端看见的是同一份（不是第二份拼出来的）。
#  它自己不下结论：问题清单与装完之后的注册表逐行打出来，判据读 stdout 判 —— 于是"装不上"是一条
#  具名红，而不是一次崩溃。
#  源文件里那一份 interface_layer_operators.cpp：这个器械**没有界面层**，与 mmdm.exe 一样交空表
#  （组合根引用它，所以它必须拿到恰好一份定义）。
add_executable(operators_install_test "${CMAKE_SOURCE_DIR}/tests/test_142_operators_install.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_operators.cpp"
  "${CMAKE_SOURCE_DIR}/src/cli/interface_layer_renderers.cpp")
mmdm_apply_common_settings(operators_install_test)
target_link_libraries(operators_install_test PRIVATE mmdm_registration)
