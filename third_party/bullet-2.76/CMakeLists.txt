# vendored Bullet 2.76（官方 tarball，登记补丁见 bullet-2.76-patches）。来源与逐文件 sha256 见同目录 PROVENANCE.txt。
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
set_target_properties(bullet276 PROPERTIES
  UNITY_BUILD ON
  UNITY_BUILD_BATCH_SIZE 8)
# GIMPACT's btBoxCollision.h and gim_box_collision.h define the same inline helpers under different
# guards (and btGImpactBvh.h reuses gim_box_set.h's guard), so the two header families must stay in
# separate batches; btContinuousConvexCollision's MAX_ITERATIONS 64 would clobber btGjkConvexCast's 32.
# Compile these three TUs separately and keep every source in the library.
set_source_files_properties(
  "${CMAKE_CURRENT_SOURCE_DIR}/src/BulletCollision/Gimpact/btGImpactShape.cpp"
  "${CMAKE_CURRENT_SOURCE_DIR}/src/BulletCollision/Gimpact/btTriangleShapeEx.cpp"
  "${CMAKE_CURRENT_SOURCE_DIR}/src/BulletCollision/NarrowPhaseCollision/btContinuousConvexCollision.cpp"
  PROPERTIES SKIP_UNITY_BUILD_INCLUSION TRUE)

# 运行时库显式 /MD，与自身代码同一个选项（issue 01 验收项）。
mmdm_set_runtime_library(bullet276)

# Bullet 头文件当系统头处理：不把它的警告算到我们头上。
target_include_directories(bullet276 SYSTEM PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/src")

# Disable Bullet's process-global profiler tree so stepping has no shared mutable profiler state.
target_compile_definitions(bullet276 PRIVATE BT_NO_PROFILE)

if(MSVC)
  # 照搬本会话已实测通过的冒烟配方（plan §3），不要顺手“改进”。
  target_compile_options(bullet276 PRIVATE
    /EHsc /O2 /W0 /DNDEBUG /DWIN32 /D_WINDOWS /D_CRT_SECURE_NO_WARNINGS)
endif()

if(CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  # btSerializer.cpp 的 19 条 C++11 窄化是 2.76 自己的初始化写法（cl 不作声，clang 默认把它当错误）；
  # 这条选项只给 bullet276，仓库级 CMAKE_CXX_FLAGS 不动。
  target_compile_options(bullet276 PRIVATE -Wno-c++11-narrowing)
elseif(CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
  # 同一个原因，GCC 的拼法。
  target_compile_options(bullet276 PRIVATE -Wno-narrowing)
endif()

message(STATUS "bullet276: ${BULLET276_SOURCE_COUNT} 个 .cpp -> STATIC bullet276")
