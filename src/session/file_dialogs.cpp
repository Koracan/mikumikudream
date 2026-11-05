#include "session/file_dialogs.h"

#include "core/env.h"

namespace mmdm {
namespace session {
namespace {

std::string quote(const std::string &text) { return std::string("'") + text + "'"; }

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

std::string declared_file_dialog_kinds(const char *separator) {
    std::string out;
    std::size_t count = 0;
    const FileDialogKind *all = all_file_dialog_kinds(&count);
    for (std::size_t i = 0; i < count; ++i) {
        if (!out.empty())
            out += separator;
        out += file_dialog_kind_name(all[i]);
    }
    return out;
}

FileDialogAnswers::FileDialogAnswers() {
    const char *value = mmdm::environment("MMDM_FILE_DIALOG_ANSWERS");
    if (value == nullptr || *value == '\0')
        return;
    armed_ = true;
    raw_ = value;
    std::size_t begin = 0;
    while (begin <= raw_.size()) {
        const std::size_t separator = raw_.find(';', begin);
        const std::string piece =
            raw_.substr(begin, separator == std::string::npos ? std::string::npos : separator - begin);
        if (!piece.empty())
            queue_.push_back(piece);
        if (separator == std::string::npos)
            break;
        begin = separator + 1;
    }
}

bool FileDialogAnswers::next_answer(const std::string &label, const std::string &what, std::string *answer,
                                    std::string *note, std::string *error) {
    if (!armed_) {
        if (error != nullptr) {
            *error =
                "[FAIL] " + what +
                ": nobody performed this step - without $MMDM_FILE_DIALOG_ANSWERS injected (armed=false) "
                "no answer can be taken from the answer queue. To drive this path: set "
                "$MMDM_FILE_DIALOG_ANSWERS=<answer>[;<answer>...] to inject the answers"
                " (the only entry point is FileDialogAnswers; under a real window gui/file_dialogs.cpp asks the person).";
        }
        return false;
    }
    if (taken_ >= queue_.size()) {
        if (error != nullptr) {
            *error = "[FAIL] " + what + ": the answer queue of $MMDM_FILE_DIALOG_ANSWERS=" + quote(raw_) +
                     " is EMPTY (" + std::to_string(taken_) + " already taken, the queue holds " +
                     std::to_string(queue_.size()) +
                     " in total) - an empty queue is a NAMED REFUSAL,"
                     " it must not be silently taken for the user cancelling or for the user answering"
                     " nothing (a button that does nothing, or a question that nothing answers, looks green).";
        }
        return false;
    }
    *answer = queue_[taken_++];
    if (note != nullptr) {
        *note = "[INFO] " + label + ":" + what + " -> " + quote(*answer) + " (answer " + std::to_string(taken_) + "/" +
                std::to_string(queue_.size()) + " of $MMDM_FILE_DIALOG_ANSWERS)";
    }
    return true;
}

}
}
