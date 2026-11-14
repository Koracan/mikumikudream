#pragma once

#include <string>

namespace mmdm {

//   The one document both front ends answer with: the schema string that names its shape, the four exit codes, the
//   Python module a script imports, the operator table this build registered, and the control port. Two front ends,
//   one shape - a reader of either document finds the same sections in the same order, and the table is the only part
//   that differs because the interface layer registers 39 names of its own.
//
//   The version is passed in: the executable knows which version it was built as, this layer does not.
const char *the_api_json_schema();
std::string the_api_json_text(const std::string &version);

}
