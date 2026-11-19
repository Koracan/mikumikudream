#include "gui/file_dialogs.h"

#include "gui/language.h"

#include <QtCore/QString>

namespace mmdm {
namespace gui {

const std::vector<FileDialogKind> &the_file_dialog_kinds() {
    static const std::vector<FileDialogKind> kinds = {
        {"open-model", "dialog.open-model.caption", "dialog.filter.model", "*.pmx", false},
        {"open-motion", "dialog.open-motion.caption", "dialog.filter.motion", "*.vmd", false},
        {"open-project", "dialog.open-project.caption", "dialog.filter.project", "*.project.json *.json", false},
        {"save-project", "dialog.save-project.caption", "dialog.filter.project", "*.project.json *.json", true},
        {"export-baked-vmd", "dialog.export-baked-vmd.caption", "dialog.filter.motion", "*.vmd", true},
    };
    return kinds;
}

const FileDialogKind *the_file_dialog_kind(const std::string &name) {
    for (const FileDialogKind &kind : the_file_dialog_kinds()) {
        if (name == kind.name)
            return &kind;
    }
    return nullptr;
}

std::string the_file_dialog_names(const char *separator) {
    std::string names;
    for (const FileDialogKind &kind : the_file_dialog_kinds())
        names += (names.empty() ? "" : separator) + std::string(kind.name);
    return names;
}

QStringList the_name_filters(const FileDialogKind &kind) {
    const QString named =
        tr(kind.filter_key) + QString::fromUtf8(" (") + QString::fromUtf8(kind.globs) + QString::fromUtf8(")");
    return QStringList{named, tr("dialog.filter.all") + QString::fromUtf8(" (*)")};
}

}
}
