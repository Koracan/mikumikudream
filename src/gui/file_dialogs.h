//      （保存失败**不许**留下半个文件；打开失败**不许**动会话）。被判据看着的那句话是
#pragma once

#include "gui/app_session.h"   // FileDialogAnswers（注入队列的**唯一**入口）

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   一个 kind = 一种文件（"导入"是**两项**：PMX 一项、VMD 一项；按扩展名分流没有了 ——
//   结论由点的是哪一项决定，不由对话框返回的那个路径决定）。
enum class FileDialogKind {
    OpenModel,      // 只要 PMX（菜单的「导入 PMX 模型」与探针的 open-model: 都是它）
    OpenMotion,     // 只要 VMD（菜单的「导入 VMD 动作」与探针的 open-motion: 都是它）
    OpenProject,    // 只要工程文件（打开工程）
    SaveProject,    // 保存工程（给默认文件名）
    ExportBakedVmd,
};

struct FileDialogRequest {
    FileDialogKind kind = FileDialogKind::OpenModel;
    std::string what;       // 点名文本里的"谁在问"（"导入 PMX / VMD"）
    std::string caption;    // 真对话框的标题
    std::string filter;     // QFileDialog 的过滤器（"名称 (*.ext);;..."；两路都记它）
    std::string suggested;  // 保存对话框的默认文件名（其它 kind 忽略）
};

FileDialogRequest file_dialog_request(FileDialogKind kind);
const char* file_dialog_kind_name(FileDialogKind kind);

struct FileDialogResult {
    bool answered = false;      // 拿到一个**通过检查**的路径
    std::string path;           // answered 时有效；**原样**（不绝对化 —— 日志里要仓库相对路径）
    bool from_queue = false;    // 路径来自注入队列（真对话框那条路是 false）
    std::string source;         // "queue" / "dialog" / "queue-exhausted" / "offscreen" / "cancel" / "<...>-rejected"
    std::string error;          // answered=false 时的点名（文件名 + 原因 + 怎么办）
    std::string report;         // 一行 [DIALOG] 报告（两条路都打它；探针原样打印）
    std::vector<std::string> notes;   // 额外要打印的行（注入那条 [INFO]；**不进**命令日志）
};

FileDialogResult ask_file(const FileDialogRequest& request, FileDialogAnswers* answers);

bool file_dialog_answer_is_usable(const FileDialogRequest& request, const std::string& path,
                                  std::string* error);

//   名字 -> 那一类。**唯一**一份名字表就是 file_dialog_kind_name()，这里按它逐类比一遍，所以
//   闭集里加一类只改那一处；名字打错一律点名拒绝（不退回一个"差不多"的类别）。
bool find_file_dialog_kind(const std::string& name, FileDialogKind* kind);
// 那一份闭集里的名字（"这个名字不在里面"那一句拒绝要把它们点出来）。
std::string declared_file_dialog_kinds();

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
