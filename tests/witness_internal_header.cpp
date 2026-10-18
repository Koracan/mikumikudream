//   票 08 的见证（内部头那一份）：没有 MMDM_SESSION_LIBRARY 的翻译单元 include 它必须编不过，
//   错误里说清"只有会话库能 include 它"；带上这个宏（会话库自己编译时）它必须编得过。
//
//   它是 witness_whitelist_header.cpp 的另一半，判据住在 tests/test_144_the_internal_headers_are_guarded.py。
//   它**编不过**，所以**不进默认构建**：由那条判据当场调编译器。
#include "session/app_session_internal.h"

void witness_internal_header() {
    //   点一格内部头里的声明：带宏那一臂绿，说明这一份真的是"拿得到内部接口"，不是空壳。
    std::string (*const quote)(const std::string &text) = &mmdm::gui::app_session_detail::quote;
    static_cast<void>(quote);
}
