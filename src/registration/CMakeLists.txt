add_library(mmdm_registration STATIC
  registration.cpp
)

mmdm_apply_common_settings(mmdm_registration)

target_include_directories(mmdm_registration PUBLIC "${CMAKE_SOURCE_DIR}/src")

get_property(MMDM_MODULE_LIBS GLOBAL PROPERTY MMDM_MODULE_LIBS)
#   算子层不在产品模块表里：它由这一处显式链一次，两个宿主都从这一条边拿到整份算子表。
target_link_libraries(mmdm_registration PUBLIC mmdm_operators ${MMDM_MODULE_LIBS})
