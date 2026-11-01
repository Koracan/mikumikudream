#pragma once

#include <cstddef>
#include <functional>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

class FileDialogAnswers;

enum class FileDialogKind {
    OpenModel,
    OpenMotion,
    OpenProject,
    SaveProject,
    ExportBakedVmd,
};

inline constexpr const char *kSuggestedProjectName = "untitled.project.json";
inline constexpr const char *kSuggestedExportName = "untitled_baked.vmd";

// 只有路径建议留在这里：标题与过滤器是文案，由窗口那一侧按 kind 从语言目录取（会话层不链 Qt）。
struct FileDialogRequest {
    FileDialogKind kind = FileDialogKind::OpenModel;
    std::string suggested;
};

FileDialogRequest file_dialog_request(FileDialogKind kind);
const char *file_dialog_kind_name(FileDialogKind kind);

struct FileDialogResult {
    bool answered = false;
    std::string path;
    bool from_queue = false;
    std::string source;
    std::string error;
    std::string report;
    std::vector<std::string> notes;
};

using AskAPerson = std::function<FileDialogResult(const FileDialogRequest &, FileDialogAnswers *)>;

bool find_file_dialog_kind(const std::string &name, FileDialogKind *kind);
std::string declared_file_dialog_kinds();

}
}
