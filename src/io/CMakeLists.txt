file(GLOB MMDM_IO_SOURCES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cpp")
file(GLOB MMDM_IO_MODULES CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/*.cppm")

add_library(mmdm_io STATIC ${MMDM_IO_SOURCES})

mmdm_add_modules(mmdm_io PUBLIC ${MMDM_IO_MODULES})

mmdm_apply_common_settings(mmdm_io)

target_include_directories(mmdm_io PUBLIC "${CMAKE_SOURCE_DIR}/src")

if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/selftest/CMakeLists.txt")
  add_subdirectory(selftest)
endif()

set(CMAKE_CXX_SCAN_FOR_MODULES OFF)
add_subdirectory("${CMAKE_SOURCE_DIR}/third_party/nanoem" "${CMAKE_BINARY_DIR}/third_party/nanoem")

set(QUIET ON)
set(BUILD_TESTING OFF)
set(PYTHON OFF)
set(PYBIND11 OFF)
set(BUILD_WEBSITE OFF)
set(IMATH_INSTALL ON)
set(BUILD_SHARED_LIBS OFF)
add_subdirectory("${CMAKE_SOURCE_DIR}/third_party/imath" "${CMAKE_BINARY_DIR}/third_party/imath")

target_include_directories(Imath INTERFACE "$<BUILD_INTERFACE:${CMAKE_SOURCE_DIR}/third_party/imath/src>")

set(USE_ARNOLD OFF)
set(USE_BINARIES OFF)
set(USE_EXAMPLES OFF)
set(USE_HDF5 OFF)
set(USE_MAYA OFF)
set(USE_PRMAN OFF)
set(USE_PYALEMBIC OFF)
set(USE_TESTS OFF)
set(ALEMBIC_BUILD_LIBS ON)
set(ALEMBIC_SHARED_LIBS OFF)
set(ALEMBIC_DEBUG_WARNINGS_AS_ERRORS OFF)
add_subdirectory("${CMAKE_SOURCE_DIR}/third_party/alembic" "${CMAKE_BINARY_DIR}/third_party/alembic")

if(MSVC)
  foreach(tgt IN ITEMS Imath Alembic)
    if(TARGET ${tgt})
      set_property(TARGET ${tgt} PROPERTY MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")
    endif()
  endforeach()
endif()

target_link_libraries(mmdm_io PUBLIC mmdm_core nanoem Alembic Imath::Imath)
