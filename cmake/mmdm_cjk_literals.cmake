# 票 04 拥有：CJK 字面量的构建期扫描，与读它的那份器械。
#
# 这一步**只出事实，不判决**（ADR-0045 的边界：构建期扫描可以存在，它只出事实）。它扫 src/ 下每个
# 带 CJK 的字符串字面量，写出一张表（tools/check_cjk_literals.py --emit），把表编进一个不进包的器械
# exe；器械在运行期把表自报成机读行（docs/agents/instrument-self-report.md），判决住在
# tests/test_94_cjk_literals.py —— 它只读那些行与 tools/cjk_literal_allowlist.jsonl，src/ 的文本
# 一个字节也不由它打开。
#
# 为什么生成失败必须让**构建**失败：一张空的表在判据那一侧与「src/ 里一条 CJK 字面量都没有」长得
# 一模一样，而后者是这个扫描不可能量到的事实（生成器任何一处读不到、写不出都带原因非零退出，见
# tools/check_cjk_literals.py 的返回码）。所以这里不吞返回码，也不写「生成不出来就跳过」：
# ninja 印出那句原因并停下。
include_guard(GLOBAL)

set(MMDM_CJK_TABLE_DIR "${CMAKE_BINARY_DIR}/generated/cjk-literals")
set(MMDM_CJK_TABLE_BASE "${MMDM_CJK_TABLE_DIR}/cjk_literal_table")

function(mmdm_add_cjk_literals_instrument)
  set(header "${MMDM_CJK_TABLE_BASE}.h")
  set(source "${MMDM_CJK_TABLE_BASE}.cpp")

  # 表依赖的输入取自扫描面本身（src/ 下的 .cpp / .h）：改一处字面量要重出表，加一份新文件也要
  # （CONFIGURE_DEPENDS 让下一次构建重新 glob）
  file(GLOB_RECURSE scanned CONFIGURE_DEPENDS
       "${CMAKE_SOURCE_DIR}/src/*.cpp" "${CMAKE_SOURCE_DIR}/src/*.h")

  # 解释器与构建其余部分同一份（tools/verify_python_pin.py 钉住的那个前缀），不另找一个是 PATH 上的
  mmdm_python_pin_root(pin_root)
  if(NOT pin_root)
    set(pin_root "${Python3_ROOT_DIR}")
  endif()
  set(python "${pin_root}/python.exe")
  if(NOT EXISTS "${python}")
    message(FATAL_ERROR
      "票 04：找不到生成 CJK 字面量表要用的解释器（${python}）。这张表是构建的一步，\"找不到就出空表\""
      "等于让判据对着 'src/ 里一条 CJK 字面量都没有' 判 —— 那是这次扫描没有量到的事实。")
  endif()

  add_custom_command(
    OUTPUT "${header}" "${source}"
    COMMAND "${python}" "${CMAKE_SOURCE_DIR}/tools/check_cjk_literals.py" --emit "${MMDM_CJK_TABLE_BASE}"
    DEPENDS "${CMAKE_SOURCE_DIR}/tools/check_cjk_literals.py" ${scanned}
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
    COMMENT "cjk literals: scanning src/ into the table the instrument reports (ticket 04)"
    VERBATIM)
  add_custom_target(mmdm_cjk_literal_table DEPENDS "${header}" "${source}")

  add_executable(cjk_literals_test "${CMAKE_SOURCE_DIR}/tests/test_94_cjk_literals.cpp" "${source}")
  mmdm_apply_common_settings(cjk_literals_test)
  target_include_directories(cjk_literals_test PRIVATE "${MMDM_CJK_TABLE_DIR}")
  # 器械自己的那份 TU 也 #include 这张表：它得在**任何**一次编译之前生成好，不只是那张 .cpp 之前
  add_dependencies(cjk_literals_test mmdm_cjk_literal_table)
endfunction()
