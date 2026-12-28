module;

#include <algorithm>
#include <iterator>
#include <memory>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

module mmdm.clifront;

import cli11;

namespace mmdm {
namespace clifront {

SplitLine split_at_separator(const std::vector<std::string> &args) {
    SplitLine line;
    const auto separator = std::find(args.begin(), args.end(), std::string("--"));
    if (separator == args.end()) {
        line.before = args;
        return line;
    }
    line.separated = true;
    line.before.assign(args.begin(), separator);
    line.after.assign(std::next(separator), args.end());
    return line;
}

void configure(CLI::App &app, std::string_view name, std::string_view description, std::string_view version) {
    app.name(std::string(name));
    app.description(std::string(description));
    app.set_help_flag("-h,--help", "this page: this command line's own gestures");
    app.allow_windows_style_options(false);
    app.require_subcommand(0, 1);
    auto formatter = std::make_shared<CLI::Formatter>();
    formatter->enable_footer_formatting(false);
    app.formatter(std::move(formatter));
    if (!version.empty())
        app.set_version_flag("-V,--version", std::string(version));
}

ParseResult parse(CLI::App &app, std::vector<std::string> args) {
    std::reverse(args.begin(), args.end());
    try {
        app.parse(std::move(args));
        return ParseResult{};
    } catch (const CLI::CallForAllHelp &) {
        return ParseResult{Outcome::Help, app.help("", CLI::AppFormatMode::All)};
    } catch (const CLI::CallForHelp &) {
        return ParseResult{Outcome::Help, app.help()};
    } catch (const CLI::CallForVersion &version) {
        return ParseResult{Outcome::Version, version.what()};
    } catch (const CLI::ParseError &problem) {
        std::string message = problem.what();
        const std::string prefix = app.get_name() + ": ";
        if (message.compare(0, prefix.size(), prefix) == 0)
            message.erase(0, prefix.size());
        return ParseResult{Outcome::Refused, std::move(message)};
    } catch (const CLI::Error &problem) {
        std::string message = problem.what();
        const std::string prefix = app.get_name() + ": ";
        if (message.compare(0, prefix.size(), prefix) == 0)
            message.erase(0, prefix.size());
        return ParseResult{Outcome::Refused, std::move(message)};
    }
}

CLI::App *add_script_command(CLI::App &parent, const char *name, const char *description, std::string &script) {
    CLI::App *command = parent.add_subcommand(name, description);
    command->add_option("script", script, "script path, or '-' to read the script from stdin")->required();
    return command;
}

std::string refusal_text(std::string_view front, std::string_view problem) {
    std::string text;
    text.reserve(front.size() + problem.size() + 18);
    text.append(front).append(": ").append(problem).append("; nothing was done");
    return text;
}

}
}
