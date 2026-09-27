# vendored Bullet 2.76（官方 tarball，未打补丁）。来源与 sha256 见同目录 README.md。
#
# 只做两件事：把 src/{LinearMath,BulletCollision,BulletDynamics} 下的 .cpp 全部编成
# 静态库 bullet276，并显式设成 /MD。tarball 自带的那几个 CMakeLists.txt 一律不使用。
file(GLOB_RECURSE BULLET276_SOURCES CONFIGURE_DEPENDS
  "${CMAKE_CURRENT_SOURCE_DIR}/src/LinearMath/*.cpp"
  "${CMAKE_CURRENT_SOURCE_DIR}/src/BulletCollision/*.cpp"
  "${CMAKE_CURRENT_SOURCE_DIR}/src/BulletDynamics/*.cpp"
)
list(LENGTH BULLET276_SOURCES BULLET276_SOURCE_COUNT)
if(BULLET276_SOURCE_COUNT LESS 100)
  message(FATAL_ERROR "Bullet 2.76 源码不完整：只找到 ${BULLET276_SOURCE_COUNT} 个 .cpp（官方 tarball 应为 115 个）")
endif()

add_library(bullet276 STATIC ${BULLET276_SOURCES})

# 运行时库显式 /MD，与自身代码同一个选项（issue 01 验收项）。
mmdm_set_runtime_library(bullet276)

# Bullet 头文件当系统头处理：不把它的警告算到我们头上。
target_include_directories(bullet276 SYSTEM PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/src")

if(MSVC)
  # 照搬本会话已实测通过的冒烟配方（plan §3），不要顺手“改进”。
  target_compile_options(bullet276 PRIVATE
    /EHsc /O2 /W0 /DNDEBUG /DWIN32 /D_WINDOWS /D_CRT_SECURE_NO_WARNINGS)
endif()

message(STATUS "bullet276: ${BULLET276_SOURCE_COUNT} 个 .cpp -> STATIC bullet276")
