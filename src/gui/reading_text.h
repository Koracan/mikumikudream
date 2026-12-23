#pragma once

#include "io/json_reader.h"

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   The few cells this layer reads out of a reading's own answer: a quotation, a number, a list of numbers, and a truth.
//   The answer is read by the one reader, so a name, a path or a diagnosis that carries a quote, a brace or a character
//   outside the basic plane reaches the panel whole. A cell the answer does not carry comes back as empty, and the caller
//   says what that means.
class Reading {
  public:
    Reading() = default;
    explicit Reading(const std::string &text);

    //   A section of the answer: the object one key carries, read as an answer of its own.
    Reading section(const char *name) const;
    bool has_section(const char *name) const;

    std::string text_cell(const char *name) const;
    double number_cell(const char *name, double fallback = 0.0) const;
    bool truth_cell(const char *name) const;
    std::vector<double> numbers_cell(const char *name) const;
    std::vector<std::string> texts_cell(const char *name) const;
    //   The objects a list carries, each read as an answer of its own: the panel's cells are lists of entries whose own
    //   keys name what they hold, not lists of bare numbers.
    std::vector<Reading> sections_cell(const char *name) const;
    long long integer_cell(const char *name, long long fallback) const;

  private:
    const json::Value *cell(const char *name) const;

    json::Value value_;
};

}
}
