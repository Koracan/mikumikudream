#pragma once

#include <string>

namespace mmdm {
namespace values {

//   The two spellings of a model's reference: the one a project file carries, relative to the file it sits in, and the
//   one a load needs, which is a path on this machine.
std::string project_relative_reference(const std::string &from_file, const std::string &target);
std::string project_resolve_reference(const std::string &from_file, const std::string &reference);

}
}
