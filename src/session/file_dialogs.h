#pragma once

#include <cstddef>
#include <functional>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

class FileDialogAnswers;

enum class FileDialogKind {
    OpenModel,
    OpenMotion,
    OpenProject,
    SaveProject,
    ExportBakedVmd,
};

struct FileDialogRequest {
    FileDialogKind kind = FileDialogKind::OpenModel;
    std::string what;
    std::string caption;
    std::string filter;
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
