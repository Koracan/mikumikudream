#include "gui/python_command.h"
#include "core/env.h"

#include <QtCore/QFile>
#include <QtCore/QFileInfo>
#include <QtCore/QString>

#include <cstdio>
#include <cstdlib>
#include <string>
#include <utility>
#include <vector>

#include "physics/physics_profile_load.h"

#include "gui/main_internal.h"

namespace mmdm {
namespace gui {
namespace {

struct ParamName {
    const char *name;
    bool takes_value;
    bool repeatable;
};

const ParamName kTakes[] = {
    {"script", true, false},          {"frame", true, false},         {"pointer", true, true},
    {"model", true, false},           {"motion", true, false},        {"start", true, false},
    {"profile", true, false},         {"substeps", true, false},      {"end", true, false},
    {"ik-graph", true, false},        {"project-load", true, false},  {"preview", true, false},
    {"no-frame-cache", false, false}, {"camera-aspect", true, false},
};

struct Given {
    std::vector<std::pair<std::string, std::string>> params;

    bool has(const std::string &name) const {
        for (const auto &pair : params) {
            if (pair.first == name)
                return true;
        }
        return false;
    }
    std::string value(const std::string &name) const {
        for (const auto &pair : params) {
            if (pair.first == name)
                return pair.second;
        }
        return std::string();
    }
    std::vector<std::string> values(const std::string &name) const {
        std::vector<std::string> out;
        for (const auto &pair : params) {
            if (pair.first == name)
                out.push_back(pair.second);
        }
        return out;
    }
};

std::string the_names_this_command_takes() {
    std::string out;
    for (const ParamName &one : kTakes) {
        if (!out.empty())
            out += ", ";
        out += std::string("--") + one.name;
    }
    return out;
}

const ParamName *the_name(const std::string &name) {
    for (const ParamName &one : kTakes) {
        if (name == one.name)
            return &one;
    }
    return nullptr;
}

bool refuse(std::string *message, const std::string &detail) {
    *message = "[FAIL] mmdm_gui python: nothing was done; " + detail;
    return false;
}

bool looks_like_a_flag(const std::string &token) { return token.size() >= 2 && token.compare(0, 2, "--") == 0; }

bool read_the_arguments(const std::vector<std::string> &argv, Given *given, std::string *message) {
    for (std::size_t i = 1; i < argv.size(); ++i) {
        const std::string &token = argv[i];
        if (!looks_like_a_flag(token))
            return refuse(message, "it takes --key value arguments, and this one is not a key: '" + token + "'");
        std::string key = token.substr(2);
        std::string value;
        bool value_in_token = false;
        const std::size_t eq = key.find('=');
        if (eq != std::string::npos) {
            value = key.substr(eq + 1);
            key = key.substr(0, eq);
            value_in_token = true;
        }
        const ParamName *declared = the_name(key);
        if (declared == nullptr) {
            return refuse(message, "it takes no parameter '--" + key + "'; the names it takes are " +
                                       the_names_this_command_takes() +
                                       ", and the one input it needs is --script (one Python file)");
        }
        if (declared->takes_value && !value_in_token) {
            if (i + 1 >= argv.size() || looks_like_a_flag(argv[i + 1]))
                return refuse(message, "--" + key + " needs a value after it");
            value = argv[++i];
        }
        if (!declared->takes_value)
            value.clear();
        if (given->has(key) && !declared->repeatable)
            return refuse(message, "it takes --" + key + " once, and it was given twice");
        given->params.emplace_back(key, value);
    }
    return true;
}

bool read_the_script_file(const std::string &path, std::string *source, std::string *why) {
    if (path.empty()) {
        *why = "--script needs a value: the path of one Python file (--script <file.py>)";
        return false;
    }
    const QFileInfo info(QString::fromStdString(path));
    if (!info.exists()) {
        *why = "--script " + path + ": cannot open the script: no file is there at this path";
        return false;
    }
    if (!info.isFile()) {
        *why = "--script " + path + ": cannot open the script: this path is not a file (" +
               (info.isDir() ? std::string("it is a directory") : std::string("it is not a regular file")) +
               "), and a script is read out of one file";
        return false;
    }
    QFile file(QString::fromStdString(path));
    if (!file.open(QIODevice::ReadOnly)) {
        *why = "--script " + path +
               ": cannot open the script: this file cannot be read (the run stops here, before anything was done)";
        return false;
    }
    const QByteArray bytes = file.readAll();
    file.close();
    *source = bytes.toStdString();
    return true;
}

bool parse_int_arg(const std::string &text, long long *out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0')
        return false;
    *out = value;
    return true;
}

bool parse_float_arg(const std::string &text, float *out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const float value = std::strtof(text.c_str(), &end);
    if (end == nullptr || *end != '\0')
        return false;
    *out = value;
    return true;
}

float the_number_in(const std::string &text) { return static_cast<float>(std::strtod(text.c_str(), nullptr)); }

//  --pointer 的一格：phase:x:y[:button[:shift|ctrl]]（例如 press:349.1:474.2:left:shift）。
bool the_pointer_request(const std::string &text, ThePointerRequest *out, std::string *why) {
    std::vector<std::string> cells;
    std::string cell;
    for (const char character : text) {
        if (character == ':') {
            cells.push_back(cell);
            cell.clear();
            continue;
        }
        cell.push_back(character);
    }
    cells.push_back(cell);
    if (cells.size() < 3 || cells.size() > 5) {
        *why = "it is written phase:x:y[:button[:shift|ctrl]] (for example press:349.1:474.2:left:shift), and this one"
               " has " +
               std::to_string(cells.size()) + " cell(s)";
        return false;
    }
    ThePointerRequest request;
    if (cells[0] == "press")
        request.phase = mmdm::session::ViewPointerPhase::Press;
    else if (cells[0] == "move")
        request.phase = mmdm::session::ViewPointerPhase::Drag;
    else if (cells[0] == "release")
        request.phase = mmdm::session::ViewPointerPhase::Release;
    else {
        *why = "its phase is '" + cells[0] + "' and the ones the product knows are press / move / release";
        return false;
    }
    for (const std::size_t at : {std::size_t(1), std::size_t(2)}) {
        char *end = nullptr;
        (void)std::strtod(cells[at].c_str(), &end);
        if (cells[at].empty() || end == nullptr || *end != '\0') {
            *why = "its " + std::string(at == 1 ? "x" : "y") + " is '" + cells[at] +
                   "' and a pixel is one number (349.1, or 20)";
            return false;
        }
    }
    request.x = the_number_in(cells[1]);
    request.y = the_number_in(cells[2]);
    if (cells.size() >= 4 && !cells[3].empty()) {
        if (cells[3] == "left")
            request.button = mmdm::session::ViewPointerButton::Left;
        else if (cells[3] == "middle")
            request.button = mmdm::session::ViewPointerButton::Middle;
        else if (cells[3] == "right")
            request.button = mmdm::session::ViewPointerButton::Right;
        else {
            *why = "its button is '" + cells[3] + "' and the ones this window knows are left / middle / right";
            return false;
        }
    }
    if (cells.size() == 5 && !cells[4].empty()) {
        if (cells[4] == "shift")
            request.shift = true;
        else if (cells[4] == "ctrl")
            request.ctrl = true;
        else {
            *why = "its modifier is '" + cells[4] + "' and the ones this window knows are shift / ctrl";
            return false;
        }
    }
    request.text = text;
    *out = request;
    return true;
}

bool read_the_session_source(const Given &given, WindowScriptRequest *request, std::string *message) {
    mmdm::session::TimelineRequest &session = request->session_request;
    if (given.has("model"))
        request->files.model = given.value("model");
    if (given.has("motion"))
        request->files.motion = given.value("motion");
    if (given.has("project-load"))
        session.project_load_path = given.value("project-load");
    if (given.has("profile"))
        session.profile = given.value("profile");
    if (given.has("ik-graph"))
        session.ik_graph_path = given.value("ik-graph");
    if (given.has("no-frame-cache"))
        session.frame_cache = false;
    if (given.has("preview")) {
        const std::string text = given.value("preview");
        session::WorldStartPoint point = session::WorldStartPoint::StartFrame;
        if (!world_start_point_for(text, &point)) {
            return refuse(message, "--preview " + text + ": it must be " + session::kPreviewExport + " or " +
                                       session::kPreviewRealTime + " (the two starting points of the world)");
        }
        session.preview = text;
    } else {
        session.preview.clear();
    }

    for (const char *const name : {"start", "end", "substeps"}) {
        const std::string flag = std::string("--") + name;
        if (!given.has(name))
            continue;
        const std::string text = given.value(name);
        long long number = 0;
        if (!parse_int_arg(text, &number))
            return refuse(message, flag + " needs a decimal integer, and this one is '" + text + "'");
        if (flag == "--substeps") {
            if (number < 1 || number > 1024)
                return refuse(message, "--substeps must be in [1, 1024], and this one is '" + text + "'");
            session.substeps = static_cast<int>(number);
            continue;
        }
        if (number < 0) {
            return refuse(message, flag + " cannot be negative (the timeline counts whole frames), and this one is '" +
                                       text + "'");
        }
        if (flag == "--start") {
            session.start_frame = static_cast<int>(number);
        } else {
            session.end_frame = static_cast<int>(number);
            session.end_pinned = true;
        }
    }
    if (given.has("frame")) {
        const std::string text = given.value("frame");
        long long number = 0;
        if (!parse_int_arg(text, &number) || number < 0)
            return refuse(message, "--frame needs a non-negative decimal integer, and this one is '" + text + "'");
        request->frame_hint = static_cast<int>(number);
        request->frame_given = true;
    }
    if (given.has("camera-aspect")) {
        const std::string text = given.value("camera-aspect");
        float aspect = 0.0f;
        if (!parse_float_arg(text, &aspect) || !(aspect > 0.0f)) {
            return refuse(message, "--camera-aspect needs a number > 0 (width over height, for example 1.6), and this"
                                   " one is '" +
                                       text + "'");
        }
        session.camera_aspect = aspect;
    }

    const char *base = mmdm::environment("MMDM_TIMELINE_TIME_BASE");
    if (base != nullptr && *base != '\0') {
        session.time_base = base;
        if (session.time_base != session::kTimeBaseInteger && session.time_base != session::kTimeBaseFloat) {
            return refuse(message, std::string("cannot read $MMDM_TIMELINE_TIME_BASE='") + session.time_base +
                                       "': only '" + session::kTimeBaseInteger + "' and '" + session::kTimeBaseFloat +
                                       "' are known");
        }
    }
    if (!session.project_load_path.empty()) {
        const char *conflict = nullptr;
        if (!request->files.model.empty())
            conflict = "model";
        else if (!request->files.motion.empty())
            conflict = "motion";
        else if (!session.ik_graph_path.empty())
            conflict = "ik-graph";
        else if (given.has("start"))
            conflict = "start";
        else if (given.has("end"))
            conflict = "end";
        else if (given.has("profile"))
            conflict = "profile";
        else if (given.has("substeps"))
            conflict = "substeps";
        else if (given.has("camera-aspect"))
            conflict = "camera-aspect";
        else if (given.has("no-frame-cache"))
            conflict = "no-frame-cache";
        if (conflict != nullptr) {
            return refuse(message, std::string("cannot take --") + conflict +
                                       " together with --project-load: every session-source parameter (model / motion"
                                       " / profile / substeps / start / end / ik-graph / frame cache / camera aspect)"
                                       " is inside that project file, and two sources would drift; change the project"
                                       " file instead, or open a session from --model");
        }
    }
    if (session.substeps > 0 && session.profile == "none") {
        return refuse(message, "cannot take --substeps with --profile none: without a stepper not one substep runs,"
                               " so the result is bit for bit the same as leaving --substeps out; give --profile"
                               " <name|path> or drop --substeps");
    }
    return true;
}

bool read_the_profile(const Given &given, WindowScriptRequest *request, std::string *message) {
    if (!given.has("profile"))
        return true;
    const std::string profile = given.value("profile");
    if (profile.empty())
        return refuse(message, "--profile needs a value: one profile name (such as stable) or one .json path"
                               " (none = plain FK/IK)");
    if (profile != "none") {
        const mmdm::PhysicsProfileLoad loaded = mmdm::resolve_physics_profile(profile);
        if (!loaded.ok()) {
            std::string joined;
            for (const std::string &line : loaded.errors) {
                if (!joined.empty())
                    joined += " | ";
                joined += line;
            }
            return refuse(message, "--profile " + profile + ": this profile cannot be installed: " + joined +
                                       " (not a single session was created; fix the path, or give a named profile)");
        }
        if (!loaded.profile.is_named_file() && !mmdm::is_documented_builtin_profile_name(profile)) {
            return refuse(message, "--profile " + profile +
                                       ": no profile file with this name was found (looked for: $MMDM_PROFILES_DIR/"
                                       "<name>.json and <mmdm_gui.exe>/../profiles/<name>.json) - a mistyped name"
                                       " must NOT silently fall back to the built-in default (that would make"
                                       " not-found look like it-ran-successfully). the documented names are only"
                                       " stable / builtin / builtin-mmd (the last one allows the built-in equivalent"
                                       " plus one [WARN]), or give the path of an existing .json; for pure FK/IK give"
                                       " none");
        }
    }
    request->profile_given = true;
    request->profile = profile;
    return true;
}

}

bool window_script_request_from(const std::vector<std::string> &argv, WindowScriptRequest *request,
                                std::string *message) {
    Given given;
    if (!read_the_arguments(argv, &given, message))
        return false;
    if (!read_the_session_source(given, request, message))
        return false;
    if (!read_the_profile(given, request, message))
        return false;
    for (const std::string &text : given.values("pointer")) {
        ThePointerRequest pointer;
        std::string why;
        if (!the_pointer_request(text, &pointer, &why)) {
            return refuse(message, "--pointer " + text + ": " + why +
                                       " (not one [POINTER] line is printed, not one window is built)");
        }
        request->pointers.push_back(pointer);
    }
    if (!given.has("script")) {
        return refuse(message, "this subcommand takes one Python file and not one was given: --script <file.py>"
                               " (it starts nothing without one: not one [STEP] line is printed, not one window is"
                               " built)");
    }
    std::string why;
    if (!read_the_script_file(given.value("script"), &request->script_source, &why)) {
        return refuse(message, why + " (this subcommand runs a script taken from ONE FILE and takes no inline source;"
                                     " a run with no script starts nothing: not one [STEP] line is printed, not one"
                                     " window is built)");
    }
    request->script_given = true;
    request->script_path = given.value("script");
    return true;
}

int runPythonCommand(const std::vector<std::string> &args, int argc, char **argv) {
    WindowScriptRequest request;
    std::string message;
    if (!window_script_request_from(args, &request, &message)) {
        std::fprintf(stderr, "%s\n", message.c_str());
        std::fflush(stderr);
        return mmdm::exit_code_refused();
    }
    return main_detail::runWindowScript(request, argc, argv);
}

}
}
