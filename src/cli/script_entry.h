#pragma once

#include <string>
#include <vector>

namespace mmdm {
namespace cli {

//   One script file on a session of its own: no window, no background host, no published port, and no claim on the name
//   the data root's host holds. Its exit code is this front end's, and a refusal the script never caught leaves the
//   code its own refusal class carries.
int run_a_script(const std::string &script, const std::vector<std::string> &script_args);

}
}
