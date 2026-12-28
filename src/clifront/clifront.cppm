module;

#include <string>
#include <string_view>
#include <vector>

export module mmdm.clifront;

import cli11;

export namespace mmdm {
namespace clifront {

struct SplitLine {
    std::vector<std::string> before;
    std::vector<std::string> after;
    bool separated = false;
};

enum class Outcome { Run, Help, Version, Refused };

struct ParseResult {
    Outcome outcome = Outcome::Run;
    std::string text;
};

SplitLine split_at_separator(const std::vector<std::string> &args);

void configure(CLI::App &app, std::string_view name, std::string_view description, std::string_view version = {});

ParseResult parse(CLI::App &app, std::vector<std::string> args);

CLI::App *add_script_command(CLI::App &parent, const char *name, const char *description, std::string &script);

std::string refusal_text(std::string_view front, std::string_view problem);

}
}
