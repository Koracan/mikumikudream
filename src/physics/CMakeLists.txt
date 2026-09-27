# src/physics/：物理（Bullet 2.76 胶水、刚体/关节、逐子步显式固定步长）——票 05。
#
# 源文件用 glob 收（CONFIGURE_DEPENDS）：新加的 .cpp 自动进库，谁都不要编辑本文件（plan §2 的约定）。
file(GLOB MMDM_PHYSICS_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_physics STATIC ${MMDM_PHYSICS_SOURCES})

mmdm_apply_common_settings(mmdm_physics)

# 让别的模块 #include "physics/physics_stepper_impl.h"
target_include_directories(mmdm_physics PUBLIC "${CMAKE_SOURCE_DIR}/src")

# bullet276：vendored Bullet 2.76（2.76 才有 setDamping 的夹取与 applyDamping 的四条规则）；
# mmdm_core：Scene / PhysicsStepper 的类型。
# mmdm_io 只是**自检算子**（physics_probe）读 PMX 用的：正式管线里物理不认识 PMX 文件格式。
target_link_libraries(mmdm_physics PUBLIC mmdm_core bullet276 PRIVATE mmdm_io)

# 登记给 CLI 链接（plan §2）：physics_probe 靠静态初始化期注册，需要 /WHOLEARCHIVE。
mmdm_register_module(physics)
