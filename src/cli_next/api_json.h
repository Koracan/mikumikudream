#pragma once

#include <string>

namespace mmdm {
namespace cli {

//   The one document this front end answers about itself: the exit codes it answers with, the Python module it embeds,
//   the operator table it reads a call by name out of, and the control port it serves. The schema string says which of
//   those sections are in it, so a reader that finds an unfamiliar one must not guess at the rest.
std::string the_api_json_text();

const char *the_api_json_schema();

}
}
