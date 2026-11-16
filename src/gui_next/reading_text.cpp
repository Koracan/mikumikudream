#include "gui_next/reading_text.h"

#include <cstdlib>

namespace mmdm {
namespace gui {
namespace {

std::size_t the_value_start(const std::string &text, const char *name) {
    const std::string key = std::string("\"") + name + "\":";
    const std::size_t at = text.find(key);
    return at == std::string::npos ? std::string::npos : at + key.size();
}

//   The value ends at the first comma or closing brace outside a nested object; a cell this layer reads is never
//   itself an object, but a section is, so the walk counts braces.
std::size_t the_value_end(const std::string &text, std::size_t from) {
    int depth = 0;
    for (std::size_t at = from; at < text.size(); ++at) {
        const char c = text[at];
        if (c == '{' || c == '[')
            ++depth;
        else if (c == '}' || c == ']') {
            if (depth == 0)
                return at;
            --depth;
        } else if (c == ',' && depth == 0) {
            return at;
        }
    }
    return text.size();
}

}

std::string the_section(const std::string &text, const char *name) {
    const std::size_t from = the_value_start(text, name);
    if (from == std::string::npos)
        return std::string();
    const std::size_t to = the_value_end(text, from);
    return text.substr(from, to - from);
}

std::string text_cell(const std::string &text, const char *name) {
    const std::size_t from = the_value_start(text, name);
    if (from == std::string::npos || from >= text.size() || text[from] != '"')
        return std::string();
    const std::size_t to = text.find('"', from + 1);
    return to == std::string::npos ? std::string() : text.substr(from + 1, to - from - 1);
}

std::string number_cell(const std::string &text, const char *name) {
    const std::size_t from = the_value_start(text, name);
    if (from == std::string::npos)
        return std::string();
    const std::size_t to = the_value_end(text, from);
    return text.substr(from, to - from);
}

bool has_cell(const std::string &text, const char *name) { return the_value_start(text, name) != std::string::npos; }

bool truth_cell(const std::string &text, const char *name) { return number_cell(text, name) == "true"; }

std::vector<double> numbers_cell(const std::string &text, const char *name) {
    std::vector<double> out;
    std::string list = number_cell(text, name);
    if (list.size() < 2 || list.front() != '[' || list.back() != ']')
        return out;
    list = list.substr(1, list.size() - 2);
    std::size_t start = 0;
    while (start <= list.size()) {
        const std::size_t comma = list.find(',', start);
        const std::string piece = list.substr(start, comma == std::string::npos ? std::string::npos : comma - start);
        if (!piece.empty())
            out.push_back(std::strtod(piece.c_str(), nullptr));
        if (comma == std::string::npos)
            break;
        start = comma + 1;
    }
    return out;
}

long long integer_cell(const std::string &text, const char *name, long long fallback) {
    const std::string cell = number_cell(text, name);
    if (cell.empty())
        return fallback;
    char *end = nullptr;
    const long long value = std::strtoll(cell.c_str(), &end, 10);
    return end == nullptr || *end != '\0' ? fallback : value;
}

}
}
