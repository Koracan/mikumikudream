//      （保存失败**不许**留下半个文件；打开失败**不许**动会话）。被判据看着的那句话是
#pragma once

#include "session/app_session.h"    // FileDialogAnswers（注入队列的**唯一**入口）
#include "session/file_dialogs.h"   // 这一族的**与窗口无关**那一半：kind 闭集、请求与结果（会话库）

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   问人要一个路径那条路（**唯一**一处实现）：队列装了答复就用它，否则开一个真对话框；
//   无头平台上（没有真窗口）那几句具名拒绝也长在这里。会话那一侧经 HostFacts::ask_a_path 要它。
FileDialogResult ask_file(const FileDialogRequest& request, FileDialogAnswers* answers);

bool file_dialog_answer_is_usable(const FileDialogRequest& request, const std::string& path,
                                  std::string* error);

//   「问一句」：一个问题 + 一列合法答案。三条路与"要一个路径"那条（ask_file）同一个形状：
//     ① 队列装了答复 ⇒ 用它（答案与路径那条路**共用同一条**队列：驱动方要喂的东西只有一个来源）；
//     ② 队列没装、有真窗口 ⇒ 开一个**真模态**问题，按钮就是那一列答案（措辞与顺序都从它出来，
//        不另写第二张名单）；关掉它 = 没人答（具名拒绝），**不**猜成某一支；
//     ③ 队列没装、没有真窗口（离屏那个空壳）⇒ 具名拒绝（什么都没做）。
//   答案不在那一列里也点名拒绝，**不**挑一个能跑下去的解释（"点错了"与"用户选了那一项"必须分得开）。
struct ChoiceAnswer {
    bool answered = false;
    std::string option;      // answered 时有效：选中的那一个答案
    std::string source;      // "queue" / "queue-exhausted" / "dialog" / "cancel" / "unarmed" /
                             // "not-an-option" / "nothing-to-ask"
    std::string error;       // answered=false 时的点名（谁在问 + 为什么 + 怎么办）
    std::vector<std::string> report;   // 要原样打出来的那几行（注入了什么、取了第几个）
};

ChoiceAnswer ask_a_question(const std::string& question, const std::vector<std::string>& options,
                            FileDialogAnswers* answers);

}  // namespace gui
}  // namespace mmdm
