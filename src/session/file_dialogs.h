#pragma once

#include <cstddef>
#include <functional>
#include <string>
#include <vector>

namespace mmdm {
namespace session {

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

using AskAPerson = std::function<FileDialogResult(const FileDialogRequest &)>;

bool find_file_dialog_kind(const std::string &name, FileDialogKind *kind);
std::string declared_file_dialog_kinds(const char *separator = ", ");

//  这一跑怎么问的现场：$MMDM_FILE_DIALOG_ANSWERS 注入的那一串答案，一次一问地从队头取。
class FileDialogAnswers {
  public:
    FileDialogAnswers();
    bool armed() const { return armed_; }
    std::size_t remaining() const { return queue_.size() - taken_; }
    std::size_t total() const { return queue_.size(); }
    const std::string &raw() const { return raw_; }
    bool next_answer(const std::string &label, const std::string &what, std::string *answer, std::string *note,
                     std::string *error);

  private:
    bool armed_ = false;
    std::string raw_;
    std::vector<std::string> queue_;
    std::size_t taken_ = 0;
};

}
}
