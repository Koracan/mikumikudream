#pragma once

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   The few cells this layer reads out of a reading's own text: a quotation, a number, a list of numbers, and a truth.
//   The text is the answer, so a reader takes what it needs from it instead of the layer keeping a second copy of the
//   cells beside it. A cell the text does not carry comes back as empty, and the caller says what that means.
std::string the_section(const std::string &text, const char *name);
std::string text_cell(const std::string &text, const char *name);
std::string number_cell(const std::string &text, const char *name);
bool has_cell(const std::string &text, const char *name);
bool truth_cell(const std::string &text, const char *name);
std::vector<double> numbers_cell(const std::string &text, const char *name);
long long integer_cell(const std::string &text, const char *name, long long fallback);

}
}
