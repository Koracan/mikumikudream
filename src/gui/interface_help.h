#pragma once

#include <string>

namespace mmdm {
namespace gui {

//   The calls that print rather than edit: one line of Python in this window's console, and the two pages of text a
//   call hands the help panel.
void register_help_calls();

//   The text one page of this window's help stands for, by the name the answer's own cell gives it: a name this build
//   has no page for answers false and writes nothing.
bool a_help_page_text(const std::string &page, std::string *text);

//   The pages this build has, as one list: a refusal names them and a script reads them off the same table.
std::string help_page_names_text(const std::string &separator);

}
}
