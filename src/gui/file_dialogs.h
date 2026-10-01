//      （保存失败**不许**留下半个文件；打开失败**不许**动会话）。被判据看着的那句话是
#pragma once

#include "gui/app_session.h"   // FileDialogAnswers（注入队列的**唯一**入口）

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

enum class FileDialogKind {
    ImportPmxVmd,   // ★ 票 02 的「导入 PMX · VMD」：**一个**对话框，过滤器同时收 *.pmx 与 *.vmd ★
    OpenModel,      // 只要 PMX（探针的 open-model: 留空走这条；票 01 立的）
    OpenMotion,     // 只要 VMD（探针的 open-motion: 留空走这条）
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

}  // namespace gui
}  // namespace mmdm
