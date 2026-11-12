#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   Bytes take a file's name in one step: they go to a part file beside the target and are renamed onto it, so a
//   reader never sees half a product, and a write that fails leaves the file that was already there untouched.
bool install_the_bytes(const std::string &target, const std::vector<std::uint8_t> &bytes, std::string *problem);

//   Bytes into a file this run is making for itself (a scratch file, a sample it generates): the file is the call's
//   own, so there is nothing to hide from a reader and no rename to take.
bool write_the_bytes(const std::string &path, const std::vector<std::uint8_t> &bytes, std::string *error);

}
}
