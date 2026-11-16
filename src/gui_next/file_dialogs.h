#pragma once

#include <QtCore/QStringList>

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   One kind of file dialog this build puts on the display: the name a call asks for it by, the two catalog keys it
//   carries (the caption of the dialog and the name of the files it starts on), the globs behind that name, and
//   whether it writes the file it picks.
struct FileDialogKind {
    const char *name;
    const char *caption_key;
    const char *filter_key;
    const char *globs;
    bool saving;
};

const std::vector<FileDialogKind> &the_file_dialog_kinds();
const FileDialogKind *the_file_dialog_kind(const std::string &name);

//   The names of the kinds in the table's order, joined by the separator the reader wants: the values cell of the
//   call, the refusal that spells them all and the reading that counts them are the same list.
std::string the_file_dialog_names(const char *separator);

//   The filters the dialog starts on, as the QML dialog takes them: the catalog's name for that kind of file and the
//   one entry that shows everything.
QStringList the_name_filters(const FileDialogKind &kind);

//   The one place the path a dialog answered is judged usable: a name the person picked, or false with the reason in
//   *problem. An open kind needs a file that is really there, a save kind needs a directory to write into: this layer
//   creates neither and leaves no half file behind.
bool the_chosen_path_is_usable(const FileDialogKind &kind, const std::string &path, std::string *problem);

}
}
