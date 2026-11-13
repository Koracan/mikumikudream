#pragma once

#include <string>
#include <vector>

class QWidget;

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

//   The one place a dialog is put on the display, and the one place the path it answered is judged usable: the path
//   the person picked, or empty with the reason in *problem. A run with no display has nobody to ask, and says so by
//   name instead of pretending the person cancelled.
std::string ask_for_a_path(QWidget *parent, const FileDialogKind &kind, std::string *problem);

//   An open kind needs a file that is really there, a save kind needs a directory to write into: this layer creates
//   neither and leaves no half file behind.
bool the_chosen_path_is_usable(const FileDialogKind &kind, const std::string &path, std::string *problem);

}
}
