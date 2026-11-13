# MikuMikuDream 顶层构建入口（票 01 拥有）。
# 模块目录用存在性检查注册，每个模块自带 CMakeLists.txt，顶层不碰别人的目录。
cmake_minimum_required(VERSION 3.20)

# 票 01：依赖行走编译器自己的 /showIncludes（规则里就是 deps = msvc）。注入与断言在
# cmake/mmdm_dep_channel.cmake —— 它由 project() 的最后一步包含，所以这行必须在 project() 之前；
# 紧跟着的 guard 查"那一段真的跑过"，两处都失效时 configure 红，而不是静默退回 depfile 通道。
set(CMAKE_PROJECT_INCLUDE "${CMAKE_CURRENT_SOURCE_DIR}/cmake/mmdm_dep_channel.cmake")

# 票 04：C 也必须在这一句里第一次 enable —— 注入只挂在顶层 project() 的末尾，一门留给子目录去第一次
# enable 的语言会静默退回 depfile 通道（见 cmake/mmdm_dep_channel.cmake 顶部）。
project(MikuMikuDream VERSION 0.1.0 LANGUAGES C CXX)
include("${CMAKE_CURRENT_SOURCE_DIR}/cmake/mmdm_dep_channel_guard.cmake")

list(APPEND CMAKE_MODULE_PATH "${CMAKE_CURRENT_SOURCE_DIR}/cmake")
include(mmdm_common)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

# 运行时库：显式 /MD。cl 默认是 /MT，与 Bullet 的 /MD 混链会报一屏 LNK2038。
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")
# 票 12：这条不是「设了就算」—— mmdm_assert_md_runtime_library() 让「有人改回 /MT 或 /MDd」
# 当场红（Debug 配置同样成立：这个变量与配置无关）。理由见那个函数的注释。
mmdm_assert_md_runtime_library()

if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
  set(CMAKE_BUILD_TYPE Release CACHE STRING "构建类型" FORCE)
endif()

# 每个 configure 都重写 <build>/compile_commands.json —— clangd（Zed 内置那个）的编译数据库。
# clangd 不继承构建时的编译器环境（INCLUDE、VCINSTALLDIR 都不在），它只信数据库里每个 TU 的
# 真实 flag / 宏 / include 路径；没有这份数据库，LSP 里每个 #include 都是 file not found。
# 只碰 IDE 侧，不改任何编译与链接产物（exe 逐字节可复现那份判据不受影响）。
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

# 单配置生成器默认把 exe 放到 <build>/src/cli/；统一到 <build>/，即 build/mmdm.exe。
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}")

message(STATUS "MikuMikuDream ${PROJECT_VERSION} | ${CMAKE_BUILD_TYPE} | runtime=${CMAKE_MSVC_RUNTIME_LIBRARY}")

add_subdirectory(third_party/bullet-2.76)

# 后续票的模块：目录/CMakeLists.txt 不存在就跳过（并行分支互不冲突，plan §2）。
# 票 01：runtime = 运行期相对 exe 定位 CPython 运行时（mmdm.exe 与 mmdm_gui.exe 共用一份）。
# control = 控制端口的声明表（不链 Qt）：窗口那一侧与 --api-json 那一侧读的是同一份，所以两个
#           可执行目标都链它，而命令行那个程序仍然不是 Qt 程序。
# cpu_render = 渲染器那一侧的声明（不链 Qt、不依赖会话）：这一版只有交错顶点格式那一处声明，
#           装配（src/session）与渲染那一侧读的因此是同一份。
foreach(module core runtime io eval physics bake report fixtures control cpu_render)
  if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/${module}/CMakeLists.txt")
    add_subdirectory("src/${module}")
  else()
    message(STATUS "跳过未实现的模块 src/${module}")
  endif()
endforeach()

add_subdirectory(src/operators)

# 票 01（clihost）：会话实现搬进一个不链 Qt 的库（src/session）。它在 mmdm_operators 之后、
# 在下面取 MMDM_MODULE_LIBS 之前加进来 —— 两个程序（mmdm.exe 与 mmdm_gui.exe）因此都链得到它，
# 而它自己只链算子层那一侧那几个库（见 src/session/CMakeLists.txt）。
add_subdirectory(src/session)

#  影子树：新会话层、新算子层、新宿主层。三个目标都进默认构建，于是编译器一定看过它们。宿主那一层是产品的宿主
#  （界面层与命令行都链它），另两层没有产品读者。
add_subdirectory(src/session_next)
add_subdirectory(src/operators_next)
add_subdirectory(src/host_next)

#  渲染那一侧：render_frame 那一条算子（无头那一路）与渲染器表的读者。它依赖会话（装配）与 cpu_render，
#  所以排在会话之后；排在组合根之前 —— 组合根要引它的清单，把它的算子一起装上。
add_subdirectory(src/render)

# 组合根（一张模块表 + 一个安装入口）：它链上面每一个模块，所以必须在它们之后加进来；而它**不**进
# MMDM_MODULE_LIBS —— 那条列表是"产品模块"，实现库一条边都不许指向这张表。两个程序与两个器械照自己的
# 链接行显式链它（见各自那一份）。
add_subdirectory(src/registration)

# 在 add_subdirectory(src/cli) 之前把模块库列表取成普通变量（plan §2）。
get_property(MMDM_MODULE_LIBS GLOBAL PROPERTY MMDM_MODULE_LIBS)
add_subdirectory(src/cli)

# ---- GUI（票 12）：Qt 由 MMDM_QT_ROOT 带进来；没设就整体跳过；设了但校验不过就是红 ----
include(mmdm_qt)
mmdm_setup_qt()
if(MMDM_QT_AVAILABLE)
  add_subdirectory(src/gui)
  #   界面层的影子树：只认识新三层，编成第二枚可执行文件，与旧那一枚并存一段时间。
  add_subdirectory(src/gui_next)
endif()

