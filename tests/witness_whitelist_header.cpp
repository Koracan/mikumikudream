//   票 08 的见证（白名单那一份）：一个**库外**的翻译单元 include 会话库的公共头必须编得过。
//
//   它与 witness_internal_header.cpp 是一对，判据住在 tests/test_144_the_internal_headers_are_guarded.py：
//   两份都用**会话库自己那一条编译命令**（同一套 include 路径与宏）编，只有内部头那一份必须编不过。
//   所以这一份**不进默认构建** —— 它证明的是"外部翻译单元拿得到这一层"，不是"产品里多一个 TU"。
#include "session/app_session.h"

namespace {

//   碰一下那个头里的一格声明：编得过就说明那个头在外面用得，不是只贴了一行 include 的空壳。
const char *const kProfileDefault = mmdm::gui::kAppSessionProfileDefault;

}  // namespace

void witness_whitelist_header() {
    static_cast<void>(kProfileDefault);
}
