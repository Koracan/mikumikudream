#pragma once

#include "format/project_document.h"

#include <cstddef>
#include <cstdint>
#include <iterator>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace format {

//   The encodings one layout is written in. This build has the text one; it refuses the other by name rather than
//   write a file the reader would refuse.
enum class Encoding { Binary, Text, kCount };

//   The names they spell, in the order their ordinals run: every list of them is read off this one table.
inline constexpr const char *kEncodingNames[] = {"binary", "text"};
static_assert(std::size(kEncodingNames) == static_cast<std::size_t>(Encoding::kCount));

const char *encoding_name(Encoding encoding);
bool encoding_from_name(std::string_view name, Encoding *encoding);

//   The eight lower case hex digits that name the layout: the first four bytes of the digest of every table's
//   canonical text. Every encoding writes this same string, so a file says which shape it is.
std::string_view format_number();

bool write_project(const ProjectDocument &doc, Encoding encoding, std::vector<std::uint8_t> *out, std::string *error);
bool read_project(const std::vector<std::uint8_t> &bytes, ProjectDocument *out, std::string *error);

//   The document's JSON Schema, generated from the same tables both encodings walk: draft 2020-12, with the format
//   number as its $id. It describes what a document may hold rather than what either encoding writes, and the rules
//   no keyword can state are named in its own description.
bool project_schema(std::string *out, std::string *error);

}
}
