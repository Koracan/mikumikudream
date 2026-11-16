#include "gui_next/file_dialogs.h"

#include "gui_next/language.h"

#include <QtCore/QDir>
#include <QtCore/QFileInfo>
#include <QtCore/QString>

namespace mmdm {
namespace gui {
namespace {

std::string quoted(const std::string &text) { return "'" + text + "'"; }

}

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

bool the_chosen_path_is_usable(const FileDialogKind &kind, const std::string &path, std::string *problem) {
    const auto fail = [&](const std::string &why) {
        if (problem != nullptr)
            *problem = std::string("the '") + kind.name + "' dialog answered " + quoted(path) + ": " + why +
                       "; nothing was done";
        return false;
    };
    if (path.empty())
        return fail("an empty path names no file");
    const QFileInfo answered(QString::fromUtf8(path.c_str()));
    if (kind.saving) {
        const QDir directory = answered.absoluteDir();
        if (!directory.exists())
            return fail("the directory to write into is not there (" + quoted(directory.absolutePath().toStdString()) +
                        "), and this layer does not create one");
        if (answered.exists() && answered.isDir())
            return fail("that name is a directory, so nothing can be written into it");
        return true;
    }
    if (!answered.exists())
        return fail("there is no file with that name (a typo, or the file was moved)");
    if (!answered.isFile())
        return fail("that is not a regular file (a directory may not pass itself off as a model, a motion or a"
                    " project)");
    return true;
}

}
}
