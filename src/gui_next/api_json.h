#pragma once

#include <string>

namespace mmdm {
namespace gui {

//   The one document this front end answers about itself: the operator table it reads a call by name out of, the exit
//   codes it answers with, and the schema string that says which of those sections are in it. A reader that finds the
//   schema unfamiliar must not guess at the missing sections.
std::string the_api_json_text();

const char *the_api_json_schema();

//   The code this front end leaves behind for one outcome. The numbers are the promise the schema above makes: a call
//   that ran and judged yes, one that ran and judged no, one that was refused, and one whose name this front end does
//   not have.
enum ExitCode {
    kJudgedYes = 0,
    kJudgedNo = 1,
    kRefused = 2,
    kNoSuchName = 3,
};

}
}
