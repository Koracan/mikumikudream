#include "gui/entries.h"

#include "session/gizmo.h"
#include "gui/param_groups.h"
#include "gui/rhi_names.h"
#include "gui/screenshot.h"
#include "session/viewport_scene.h"

#include "io/json_writer.h"

#include "operators/registry.h"

#include <cstdio>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

std::string screenshot_size_help() {
    char buffer[160];
    std::snprintf(buffer, sizeof(buffer), "width and height as WxH, both above zero (default %dx%d)",
                  kDefaultScreenshotWidth, kDefaultScreenshotHeight);
    return std::string(buffer);
}

std::string instances_help() {
    return std::string("where the two instances are placed (default ") + session::kDefaultInstancesSpec +
           " = instance 1 along x +30)";
}

const char *const CAMERA_HELP = "a camera VMD, optional; it wins over the camera track inside motion";
const char *const FRAME_HELP = "the frame to show (default 0)";
const char *const PRINT_VERTICES_HELP =
    "how many vertices of each instance the JSON carries (default 8; 0 writes all of them)";
const char *const SHOT_HELP = "where to save the framebuffer as a PNG, for looking at; it is not a check";
const char *const OUTPUT_HELP = "also write this run's data to that JSON file";

std::string backend_help() {
    std::string accepted;
    for (const std::string &name : session::rhi_names()) {
        if (!accepted.empty())
            accepted += " / ";
        accepted += name;
    }
    return "the render backend to create; one of: " + accepted +
           " (default d3d11). $MMDM_RHI_BACKEND asks for one too, and a name this build does not "
           "know is refused rather than turned into the default one";
}

const std::vector<Entry> &table() {
    static const std::vector<Entry> kEntries = {
        {"python",
         EntryVisibility::Visible,
         "open one session out of the session-source parameters, run one Python file on its real window, "
         "and report what that script concluded",
         entry_params(
             {
                 {"script", true, true,
                  "the only input of this entry: one Python file run on this window through the operators. A file "
                  "only: this entry takes no inline source"},
                 {"frame", false, true, "the frame the session opens on (default: the session's first frame)"},
                 {"shot", false, true,
                  "write one PNG of the real window after the script, to look at (not a judgement)"},
                 {"pointer", false, true,
                  "hand one real pointer event to the viewport widget after the script: "
                  "phase:x:y[:button[:shift|ctrl]] (press / move / release), repeat this parameter. This is the"
                  " mouse itself - the widget hands it on and every step is one operator call; each one prints"
                  " a [POINTER] line with the call the door reported",
                  true},
             },
             session_source_params(), session_range_params(), session_load_params()),
         {},
         {{"op", "this entry takes --script and the old verb dialect is gone; a window operation is an "
                 "operator call inside that script"}}},
        {"version",
         EntryVisibility::Visible,
         "print this program's version and the Qt version it was built and runs against",
         {},
         {{"--version", "", "-v"}}},
        {"self_test",
         EntryVisibility::Internal,
         "build one minimal window with no display and print one line of check results",
         {},
         {{"--self-test", "", ""}}},
        {"smoke_test",
         EntryVisibility::Internal,
         "build the whole widget tree with no display and check every key widget by name",
         {},
         {{"--smoke-test", "", ""}}},
        {"screenshot",
         EntryVisibility::Visible,
         "build the window and save it as a PNG file, so you can look at it",
         {
             {"output", true, true, "where the PNG is written"},
             {"size", false, true, screenshot_size_help()},
         },
         {{"--screenshot", "output", ""}, {"--screenshot-size", "size", ""}}},
        {"timeline_window", EntryVisibility::Visible,
         "open a real window with a session on it, so the timeline can be scrubbed and played by hand",
         entry_params(
             {
                 {"frame", false, true, "the frame the cursor opens on (default: the session's first frame)"},
                 {"shot", false, true,
                  "save the window as a PNG so you can look at it; it is not an acceptance instrument"},
             },
             session_source_params(), session_range_params(), session_load_params())},
        {"timeline_probe", EntryVisibility::Internal,
         "build the widget tree with no display, find the timeline controls by objectName and really "
         "drive them: set the frame, play, tick, pause, one line of live values per step",
         entry_params({}, session_source_params(), session_range_params(), session_load_params(), scrub_params())},
        {"viewport_render", EntryVisibility::Visible,
         "open a real window, draw the viewport in it, and report the backend, the frames and the "
         "uploaded identity",
         entry_params(
             {
                 {"output", false, true, OUTPUT_HELP},
                 {"shot", false, true, SHOT_HELP},
                 {"camera", false, true, CAMERA_HELP},
                 {"frame", false, true, FRAME_HELP},
                 {"instances", false, true, instances_help()},
                 {"print-vertices", false, true, PRINT_VERTICES_HELP},
                 {"backend", false, true, backend_help()},
             },
             session_source_params(), viewport_params())},
        {"gizmo_probe", EntryVisibility::Internal,
         "feed the same operators to the real viewport widget and to a headless twin, then compare "
         "the two bit for bit",
         entry_params(
             {
                 {"op", true, true,
                  "only pick / select / hit / drag / grab run here; repeat this parameter; " +
                      session::gizmo_op_syntax_text(),
                  true},
                 {"frame", false, true, "the frame this run evaluates (default: the start frame)"},
                 member_param("session_load_params", "preview"),
             },
             session_source_params(), session_range_params(), viewport_params())},
        {"gizmo_window", EntryVisibility::Visible,
         "drive the gizmo in a real window, re-uploading the scene after every edit so the picture "
         "follows",
         entry_params(
             {
                 {"op", true, true,
                  "only pick / select / hit / drag / grab run here; repeat this parameter; " +
                      session::gizmo_op_syntax_text(),
                  true},
                 {"frame", false, true, "the frame this run evaluates (default: the start frame)"},
                 {"shot", false, true, "save the frame buffer after the last operator (to look at, not to judge)"},
                 {"shot-before", false, true, "save the frame buffer before the first operator (to look at)"},
                 member_param("session_load_params", "preview"),
             },
             session_source_params(), session_range_params(), viewport_params())},
        {"rhi_probe",
         EntryVisibility::Internal,
         "create the render backend with no window attached and run the same backend verdict the "
         "real window runs",
         {
             {"backend", false, true, backend_help()},
         }},
        {"skin_arms",
         EntryVisibility::Visible,
         "draw one frame twice on the offscreen device -- once with the skinning in the vertex shader (the still"
         " mesh and this beat's bone matrix stream) and once with the vertices the cpu skinned -- and report how"
         " many pixels of the two pictures differ; 0 differing pixels is the judgement",
         {
             {"model", true, true, "the PMX whose geometry is drawn"},
             {"motion", false, true, "a VMD; the frame it names is drawn"},
             {"frame", false, true, FRAME_HELP},
             {"size", false, true, "WxH, both above zero (default 1280x800)"},
             {"shader-output", false, true, "also write the vertex-shader arm there as a PNG"},
             {"cpu-output", false, true, "also write the cpu arm there as a PNG"},
         }},
    };
    return kEntries;
}

const EntryParam *find_param(const Entry &entry, const std::string &name) {
    for (const EntryParam &param : entry.params) {
        if (param.name == name)
            return &param;
    }
    return nullptr;
}

std::string declared_text(const Entry &entry) {
    if (entry.params.empty())
        return "it declares no parameters";
    std::string out;
    for (const EntryParam &param : entry.params) {
        if (!out.empty())
            out += ", ";
        out += "--" + param.name;
    }
    return "it declares: " + out;
}

bool looks_like_a_flag(const std::string &token) { return token.size() >= 2 && token.compare(0, 2, "--") == 0; }

const EntryRetiredParam *find_retired_param(const Entry &entry, const std::string &name) {
    for (const EntryRetiredParam &retired : entry.retired) {
        if (retired.name == name)
            return &retired;
    }
    return nullptr;
}

EntryArgs refuse_unknown_parameter(const Entry &entry, const std::string &parameter) {
    const std::string name = parameter.compare(0, 2, "--") == 0 ? parameter.substr(2) : parameter;
    if (const EntryRetiredParam *retired = find_retired_param(entry, name))
        return refuse_entry(entry, "no longer takes " + parameter, retired->why);
    return refuse_entry(entry, "has no parameter " + parameter,
                        declared_text(entry) + "; an argument this entry does not declare would be silently ignored, "
                                               "so it is refused");
}

}

EntryArgs refuse_entry(const Entry &entry, const std::string &detail, const std::string &because) {
    EntryArgs args;
    args.refused = true;
    args.exit_code = mmdm::exit_code_refused();
    args.message = "[FAIL] entry '" + entry.name + "' " + detail + " (" + because + "); nothing was done";
    return args;
}

bool EntryArgs::has(const std::string &name) const {
    for (const auto &pair : params) {
        if (pair.first == name)
            return true;
    }
    return false;
}

std::string EntryArgs::value(const std::string &name) const {
    for (const auto &pair : params) {
        if (pair.first == name)
            return pair.second;
    }
    return std::string();
}

std::vector<std::string> EntryArgs::values(const std::string &name) const {
    std::vector<std::string> out;
    for (const auto &pair : params) {
        if (pair.first == name)
            out.push_back(pair.second);
    }
    return out;
}

const std::vector<Entry> &entries() { return table(); }

const Entry *find_entry(const std::string &name) {
    for (const Entry &entry : table()) {
        if (entry.name == name)
            return &entry;
    }
    return nullptr;
}

bool is_entry_name(const std::string &name) { return find_entry(name) != nullptr; }

const Entry *find_legacy_flag(const std::string &flag, const EntryLegacyFlag **legacy) {
    if (flag.empty() || flag[0] != '-')
        return nullptr;
    for (const Entry &entry : table()) {
        for (const EntryLegacyFlag &spelled : entry.legacy) {
            if (spelled.flag == flag || (!spelled.short_flag.empty() && spelled.short_flag == flag)) {
                if (legacy != nullptr)
                    *legacy = &spelled;
                return &entry;
            }
        }
    }
    return nullptr;
}

EntryArgs parse_entry_args(const Entry &entry, const std::vector<std::string> &argv, std::size_t from) {
    EntryArgs args;
    for (std::size_t i = from; i < argv.size(); ++i) {
        const std::string &token = argv[i];
        if (token == "--help" || token == "-h") {
            if (i + 1 != argv.size()) {
                return refuse_entry(entry, "was asked for its help together with " + argv[i + 1],
                                    "asking for the help and running the entry are two different requests");
            }
            args.help = true;
            return args;
        }
        if (token.size() < 3 || token.compare(0, 2, "--") != 0) {
            return refuse_entry(entry, "takes --key value arguments, got this one: " + token,
                                "the parameters of an entry are named");
        }
        std::string key = token.substr(2);
        std::string value;
        bool value_in_token = false;
        const std::size_t eq = key.find('=');
        if (eq != std::string::npos) {
            value = key.substr(eq + 1);
            key = key.substr(0, eq);
            value_in_token = true;
        }
        if (key.empty()) {
            return refuse_entry(entry, "got an empty parameter name in " + token, "a parameter is named");
        }
        const EntryParam *declared = find_param(entry, key);
        if (declared == nullptr)
            return refuse_unknown_parameter(entry, "--" + key);
        if (declared->takes_value && !value_in_token) {
            if (i + 1 >= argv.size() || looks_like_a_flag(argv[i + 1])) {
                return refuse_entry(entry, "needs a value after --" + key,
                                    declared->required ? "it is required" : "it takes a value");
            }
            value = argv[++i];
        }
        if (!declared->takes_value)
            value.clear();
        if (args.has(key) && !declared->repeatable) {
            return refuse_entry(entry, "got --" + key + " twice", "an entry takes each parameter once");
        }
        args.params.emplace_back(key, value);
    }
    for (const EntryParam &param : entry.params) {
        if (param.required && !args.has(param.name)) {
            return refuse_entry(entry, "requires --" + param.name, "it is the one parameter this entry needs");
        }
    }
    return args;
}

std::string entry_list_text() {
    std::string out = "entries:\n";
    for (const Entry &entry : table()) {
        if (entry.visibility != EntryVisibility::Visible)
            continue;
        out += "  " + entry.name + "\n        " + entry.summary + "\n";
    }
    return out;
}

std::string entry_help_text(const Entry &entry) {
    std::string out = entry.name + ": " + entry.summary + "\n";
    out += "\nusage:\n  mmdm_gui " + entry.name;
    for (const EntryParam &param : entry.params) {
        if (param.required) {
            out += " --" + param.name;
            if (param.takes_value)
                out += " <value>";
            continue;
        }
        out += " [--" + param.name;
        if (param.takes_value)
            out += " <value>";
        out += "]";
    }
    out += "\n\nparams:\n";
    if (entry.params.empty()) {
        out += "  (none)\n";
        return out;
    }
    std::vector<std::string> tokens;
    std::size_t width = 0;
    for (const EntryParam &param : entry.params) {
        std::string token = "--" + param.name + (param.takes_value ? " <value>" : " (flag)");
        if (token.size() > width)
            width = token.size();
        tokens.push_back(token);
    }
    for (std::size_t i = 0; i < entry.params.size(); ++i) {
        const EntryParam &param = entry.params[i];
        out += "  " + tokens[i] + std::string(width - tokens[i].size() + 2, ' ') +
               (param.required ? "required" : "optional");
        if (!param.help.empty())
            out += "  " + param.help;
        out += "\n";
    }
    return out;
}

std::string help_header_text() {
    const char *const usage[] = {
        "mmdm_gui",
        "mmdm_gui <entry> [--key value ...]",
        "mmdm_gui --help <entry>",
    };
    const char *const meaning[] = {
        "open the window",
        "run one entry",
        "that entry's parameters in full",
    };
    std::size_t width = 0;
    for (const char *const form : usage) {
        if (std::string(form).size() > width)
            width = std::string(form).size();
    }
    std::string out = "usage:\n";
    for (std::size_t i = 0; i < sizeof(usage) / sizeof(usage[0]); ++i) {
        out += "  " + std::string(usage[i]) + std::string(width - std::string(usage[i]).size() + 3, ' ') + meaning[i] +
               "\n";
    }
    out += "\nglobal flags:\n";
    out += "  --help, -h      list the entries, one line each; name an entry for its parameters\n";
    out += "  --version, -v   print this program's version and the Qt version it was built against\n";
    out += "  --port <n>      with no entry: listen on that control port (0 = a free one the system picks)\n";
    out += "  --no-port       with no entry: do not listen on a control port for this run\n";
    out += "  --api-json      the registry and both Python exits as machine-readable JSON (reads them,\n";
    out += "                  runs nothing)\n";
    out += "\n";
    out += entry_list_text();
    out += "\n(--help reads the entry table and runs nothing; it writes nothing either)\n";
    return out;
}

}
}
