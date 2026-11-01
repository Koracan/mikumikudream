// 没有 MMDM_SESSION_LIBRARY 的翻译单元 include 它必须编不过；它不进默认构建，由判据当场调编译器
#include "session/app_session_internal.h"

void witness_internal_header() {
    std::string (*const quote)(const std::string &text) = &mmdm::session::app_session_detail::quote;
    static_cast<void>(quote);
}
