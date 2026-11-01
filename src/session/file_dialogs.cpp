#include "session/file_dialogs.h"

namespace mmdm {
namespace session {
namespace {

const FileDialogKind *all_file_dialog_kinds(std::size_t *count) {
    static const FileDialogKind kAll[] = {FileDialogKind::OpenModel, FileDialogKind::OpenMotion,
                                          FileDialogKind::OpenProject, FileDialogKind::SaveProject,
                                          FileDialogKind::ExportBakedVmd};
    if (count != nullptr)
        *count = sizeof(kAll) / sizeof(kAll[0]);
    return kAll;
}

}

FileDialogRequest file_dialog_request(FileDialogKind kind) {
    FileDialogRequest request;
    request.kind = kind;
    switch (kind) {
    case FileDialogKind::OpenModel:
    case FileDialogKind::OpenMotion:
    case FileDialogKind::OpenProject:
        break;
    case FileDialogKind::SaveProject:
        request.suggested = kSuggestedProjectName;
        break;
    case FileDialogKind::ExportBakedVmd:
        request.suggested = kSuggestedExportName;
        break;
    }
    return request;
}

const char *file_dialog_kind_name(FileDialogKind kind) {
    switch (kind) {
    case FileDialogKind::OpenModel:
        return "open-model";
    case FileDialogKind::OpenMotion:
        return "open-motion";
    case FileDialogKind::OpenProject:
        return "open-project";
    case FileDialogKind::SaveProject:
        return "save-project";
    case FileDialogKind::ExportBakedVmd:
        return "export-baked-vmd";
    }
    return "unknown";
}

bool find_file_dialog_kind(const std::string &name, FileDialogKind *kind) {
    std::size_t count = 0;
    const FileDialogKind *all = all_file_dialog_kinds(&count);
    for (std::size_t i = 0; i < count; ++i) {
        if (name == file_dialog_kind_name(all[i])) {
            if (kind != nullptr)
                *kind = all[i];
            return true;
        }
    }
    return false;
}

std::string declared_file_dialog_kinds() {
    std::string out;
    std::size_t count = 0;
    const FileDialogKind *all = all_file_dialog_kinds(&count);
    for (std::size_t i = 0; i < count; ++i) {
        if (!out.empty())
            out += ", ";
        out += file_dialog_kind_name(all[i]);
    }
    return out;
}

}
}
