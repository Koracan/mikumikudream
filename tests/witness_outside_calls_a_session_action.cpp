//   票 07 的见证（反证那一臂）：一个**库外**的翻译单元调一条会话操作，**必须编不过**。
//
//   它与 tests/test_148_the_session_actions_are_the_library_private.py 是一对：
//     * 这一份（库外调 set_frame）编得过 ⇒ 会话操作又回到了公共面上，那条判据红并点名 set_frame；
//     * 同一个模块生成的另一份（库外的宿主面，每一类各点一次）必须编得过 —— 否则"库外编不过"可以靠
//       "什么都编不过"成立，这条读数就什么都不判。
//   两份都用**会话库自己那一条编译命令**（同一套 include 路径，只去掉 MMDM_SESSION_LIBRARY —— 于是这一份
//   与 src/gui 里任何一份翻译单元一样，是一个普通的外部翻译单元）。所以它**不进默认构建**：它要证明的是
//   "外面够不到会话操作"，不是"产品里多一个 TU"。
#include "session/app_session.h"

void witness_outside_calls_a_session_action(mmdm::gui::AppSession& session_) {
    //   会话操作：会话上最小的、会改变会话的一步（票面第一条）。库里只有声明表那一行的实现能调它。
    session_.set_frame(3);
}
