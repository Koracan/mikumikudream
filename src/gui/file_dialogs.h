#pragma once

#include "session/app_session.h"
#include "session/file_dialogs.h"

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

session::FileDialogResult ask_file(const session::FileDialogRequest &request, session::FileDialogAnswers *answers);

bool file_dialog_answer_is_usable(const session::FileDialogRequest &request, const std::string &path,
                                  std::string *error);

struct ChoiceAnswer {
    bool answered = false;
    std::string option;
    std::string source;
    std::string error;
    std::vector<std::string> report;
};

ChoiceAnswer ask_a_question(const std::string &question, const std::vector<std::string> &options,
                            session::FileDialogAnswers *answers);

}
}
