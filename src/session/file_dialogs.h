//   「要一个路径」这一族里**与窗口无关**的那一半：有哪几类文件、每一类问的是什么、以及那个
//   kind 闭集的名字。它住会话库（不链 Qt）—— 因为"一行菜单项要点哪一种文件"是会话上那些动作的事
//   （OpenModel / OpenMotion / OpenProject / SaveProject / ExportBakedVmd），而**问人那一半**
//   （真的 QFileDialog / 真的 QMessageBox 与"有没有真窗口"那个判定）住界面层：
//   gui/file_dialogs.{h,cpp}。会话那边要用对话框时经 HostFacts::ask_a_path 把它要回来
//   （界面层的读数与实现是宿主交进来的，会话库自己问不到）。
#pragma once

#include <cstddef>
#include <functional>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   注入队列那一族的**唯一**入口住会话那一侧（session/app_session.h 里的 FileDialogAnswers）：
//   这里是"问人"，那里是"谁喂了答案"，两半各自只要一个指针就能对上。
class FileDialogAnswers;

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

//   「问人要一个路径」那一半：界面层的实现（真对话框；无头平台上就是那几句具名拒绝）。
//   它整份收下请求与那条注入队列，交回来的就是会话要的那份结论 —— 会话那一侧不再分第二段判定。
//   缺省（没有界面层的宿主）⇒ 会话自己给一句具名拒绝，什么都不做。
using AskAPerson = std::function<FileDialogResult(const FileDialogRequest&, FileDialogAnswers*)>;

//   名字 -> 那一类。**唯一**一份名字表就是 file_dialog_kind_name()，这里按它逐类比一遍，所以
//   闭集里加一类只改那一处；名字打错一律点名拒绝（不退回一个"差不多"的类别）。
bool find_file_dialog_kind(const std::string& name, FileDialogKind* kind);
// 那一份闭集里的名字（"这个名字不在里面"那一句拒绝要把它们点出来）。
std::string declared_file_dialog_kinds();

}  // namespace gui
}  // namespace mmdm
