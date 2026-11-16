# vendored BLAKE3 1.8.7（CC0-1.0 或 Apache-2.0）：值的身份就是它算的 32 字节。来源、pin 与 sha256 见同目录
# PROVENANCE.txt，许可正文是同目录的 LICENSE_CC0 与 LICENSE_A2。
#
# 只做三件事：把 vendor/c 下的 C 文件编成静态库 blake3；给 SIMD 那四个文件各配自己的指令集开关（走哪一条由
# vendor/c/blake3_dispatch.c 在运行期按 cpuid 选，不由编译期决定）；显式设成 /MD。
#
# 上游 c/CMakeLists.txt 不使用：它的 project() 会重设版本与语言，PUBLIC 要求 cxx_std_20，还带 install 与 CTest，
# 这些都会漏进我们的范围。none 与 x86-intrinsics 两种配置由本文件直接表达；带汇编的 amd64-asm 那一条不走：
# 本仓工具链是 clang-cl，MASM 那套 .asm 要另一个汇编器，而 c/ 里的 SIMD C 文件已经覆盖同一条路。
add_library(blake3 STATIC
  "${CMAKE_CURRENT_SOURCE_DIR}/vendor/c/blake3.c"
  "${CMAKE_CURRENT_SOURCE_DIR}/vendor/c/blake3_dispatch.c"
  "${CMAKE_CURRENT_SOURCE_DIR}/vendor/c/blake3_portable.c"
)

mmdm_set_runtime_library(blake3)
target_include_directories(blake3 SYSTEM PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/vendor/c")

if(MSVC)
  target_compile_options(blake3 PRIVATE /utf-8)
endif()

if(CMAKE_SIZEOF_VOID_P EQUAL 8 AND CMAKE_SYSTEM_PROCESSOR MATCHES "^(AMD64|amd64|x86_64|X86_64)$")
  if(CMAKE_C_COMPILER_ID MATCHES "Clang")
    set(_blake3_sse2 "-msse2")
    set(_blake3_sse41 "-msse4.1")
    set(_blake3_avx2 "-mavx2")
    set(_blake3_avx512 "-mavx512f -mavx512vl")
  elseif(MSVC)
    set(_blake3_sse2 "/arch:SSE2")
    set(_blake3_sse41 "/arch:AVX")
    set(_blake3_avx2 "/arch:AVX2")
    # /arch:AVX512 是 VS2022 之后才有的开关：这里不给它，AVX-512 那一条由下面的 BLAKE3_NO_AVX512 关掉。
  endif()
endif()

if(DEFINED _blake3_sse2)
  target_sources(blake3 PRIVATE
    "${CMAKE_CURRENT_SOURCE_DIR}/vendor/c/blake3_sse2.c"
    "${CMAKE_CURRENT_SOURCE_DIR}/vendor/c/blake3_sse41.c"
    "${CMAKE_CURRENT_SOURCE_DIR}/vendor/c/blake3_avx2.c")
  set_source_files_properties("${CMAKE_CURRENT_SOURCE_DIR}/vendor/c/blake3_sse2.c"
    PROPERTIES COMPILE_FLAGS "${_blake3_sse2}")
  set_source_files_properties("${CMAKE_CURRENT_SOURCE_DIR}/vendor/c/blake3_sse41.c"
    PROPERTIES COMPILE_FLAGS "${_blake3_sse41}")
  set_source_files_properties("${CMAKE_CURRENT_SOURCE_DIR}/vendor/c/blake3_avx2.c"
    PROPERTIES COMPILE_FLAGS "${_blake3_avx2}")
  if(DEFINED _blake3_avx512)
    target_sources(blake3 PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/vendor/c/blake3_avx512.c")
    set_source_files_properties("${CMAKE_CURRENT_SOURCE_DIR}/vendor/c/blake3_avx512.c"
      PROPERTIES COMPILE_FLAGS "${_blake3_avx512}")
  else()
    target_compile_definitions(blake3 PRIVATE BLAKE3_NO_AVX512)
  endif()
  message(STATUS "[mmdm] vendored blake3: x86-64 SIMD C files, one instruction set each, dispatch by cpuid")
else()
  target_compile_definitions(blake3 PRIVATE
    BLAKE3_USE_NEON=0 BLAKE3_NO_SSE2 BLAKE3_NO_SSE41 BLAKE3_NO_AVX2 BLAKE3_NO_AVX512)
  message(STATUS "[mmdm] vendored blake3: portable configuration (no SIMD instructions on this target)")
endif()
