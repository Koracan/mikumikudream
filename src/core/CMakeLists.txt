file(GLOB MMDM_CORE_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")

add_library(mmdm_core STATIC ${MMDM_CORE_SOURCES})

mmdm_apply_common_settings(mmdm_core)

target_include_directories(mmdm_core PUBLIC "${CMAKE_SOURCE_DIR}/src")

#  器械：把两条值门走一个来回（装载→写出逐字段相同；写出→装载身份相同），自报成机读行
#  （判据是 tests/test_411_*.py）。它只链 core，不进包。
add_executable(value_doors_test "${CMAKE_SOURCE_DIR}/tests/test_411_the_value_doors_round_trip.cpp")
mmdm_apply_common_settings(value_doors_test)
target_link_libraries(value_doors_test PRIVATE mmdm_core)

#  器械：把第十六道写门（同名控制器轨让位给骨键）当成函数走一遍（同一份旧值同一笔掉落造出同一份新值、
#  旧值一个字节不变、同名轨消失而邻居与骨轨不动、delta 的两头与它带走的键数、拒绝文本逐字），
#  自报成机读行（判据是 tests/test_412_*.py）。它不进包。
add_executable(controller_track_drop_door_test "${CMAKE_SOURCE_DIR}/tests/test_412_the_controller_track_drop_is_a_door.cpp")
mmdm_apply_common_settings(controller_track_drop_door_test)
target_link_libraries(controller_track_drop_door_test PRIVATE mmdm_core)

mmdm_register_module(core)
