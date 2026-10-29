#include "core/switch.h"
#include "io/json_writer.h"
#include "io/pmx_reader.h"
#include "operators/registry.h"
#include "report/digest.h"
#include "session/screenshot_limits.h"
#include "session/timeline_internal.h"
#include "session/viewport_backends.h"
#include "session/viewport_scene.h"
#include "core/env.h"

#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <system_error>
#include <vector>

namespace mmdm {
namespace {

using gui::kDefaultInstancesSpec;
using gui::ViewportScene;
using gui::ViewportSceneRequest;

bool parse_int(const std::string &text, long long &out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const long long value = std::strtoll(text.c_str(), &end, 10);
    if (end == nullptr || *end != '\0')
        return false;
    out = value;
    return true;
}

std::string value_of(const Params &params, const char *name) {
    const auto it = params.find(name);
    return it == params.end() ? std::string() : it->second;
}

bool names(const Params &params, const char *name) { return params.find(name) != params.end(); }

std::string lower(std::string text) {
    for (char &c : text)
        c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return text;
}

bool backend_accepted(const std::string &name) {
    for (const std::string &accepted : gui::rhi_names()) {
        if (lower(name) == accepted)
            return true;
    }
    return false;
}

std::string accepted_backends_text() {
    std::string text;
    for (const std::string &accepted : gui::rhi_names()) {
        if (!text.empty())
            text += " / ";
        text += accepted;
    }
    return text;
}

std::string start_help() {
    char buffer[160];
    std::snprintf(buffer, sizeof(buffer), "the first frame of the range this run evaluates (default %d)",
                  ViewportSceneRequest().start_frame);
    return std::string(buffer);
}

std::string instances_help() {
    return std::string("where the two instances are placed (default ") + kDefaultInstancesSpec +
           " = instance 1 along x +30); assembly and picking read the same parsing";
}

std::string viewport_size_help() {
    char buffer[220];
    std::snprintf(buffer, sizeof(buffer),
                  "the viewport pixels as WxH, both sides above zero (default %dx%d); assembly and "
                  "picking read this one pair",
                  ViewportSceneRequest().width, ViewportSceneRequest().height);
    return std::string(buffer);
}

std::string backend_help() {
    return std::string("the render backend this reading would ask for; it creates none (this reading only"
                       " assembles bytes), so the name is checked against the ones this build accepts: ") +
           accepted_backends_text() +
           ". $MMDM_RHI_BACKEND asks for one too, and a name this build does not know is refused rather"
           " than turned into the default one";
}

std::string print_vertices_help() {
    char buffer[200];
    std::snprintf(buffer, sizeof(buffer),
                  "how many vertices of each instance the JSON carries (default %d; 0 writes all of them)",
                  ViewportSceneRequest().print_vertices);
    return std::string(buffer);
}

bool parse_viewport_size(const std::string &text, int &width, int &height) {
    std::size_t begin = 0;
    std::size_t end = text.size();
    while (begin < end && (text[begin] == ' ' || text[begin] == '\t'))
        begin++;
    while (end > begin && (text[end - 1] == ' ' || text[end - 1] == '\t'))
        end--;
    const std::string trimmed = text.substr(begin, end - begin);
    std::size_t separator = std::string::npos;
    for (std::size_t i = 0; i < trimmed.size(); i++) {
        if (trimmed[i] != 'x' && trimmed[i] != 'X')
            continue;
        if (separator != std::string::npos)
            return false;
        separator = i;
    }
    if (separator == std::string::npos || separator == 0 || separator == trimmed.size() - 1)
        return false;
    long long parsed_width = 0;
    long long parsed_height = 0;
    if (!parse_int(trimmed.substr(0, separator), parsed_width) ||
        !parse_int(trimmed.substr(separator + 1), parsed_height)) {
        return false;
    }
    if (parsed_width <= 0 || parsed_height <= 0)
        return false;
    if (parsed_width > gui::kMaxScreenshotSide || parsed_height > gui::kMaxScreenshotSide)
        return false;
    width = static_cast<int>(parsed_width);
    height = static_cast<int>(parsed_height);
    return true;
}

std::string request_from_params(const Params &params, ViewportSceneRequest &request, std::string &backend_note) {
    request.model_path = value_of(params, "model");
    request.motion_path = value_of(params, "motion");
    request.camera_path = value_of(params, "camera");
    request.instances_spec = kDefaultInstancesSpec;
    if (!value_of(params, "instances").empty())
        request.instances_spec = value_of(params, "instances");
    if (const char *corrupt = mmdm::environment("MMDM_VIEWPORT_CORRUPT_VERTEX")) {
        request.corrupt_vertex = corrupt;
    }

    if (request.model_path.empty()) {
        return "viewport_dump requires --model <file.pmx>: the geometry it reports is the evaluator's own"
               " skinning result, and with no model there is nothing to assemble; nothing was done";
    }

    long long number = 0;
    for (const char *const name : {"start", "frame"}) {
        if (!names(params, name) || value_of(params, name).empty())
            continue;
        const std::string text = value_of(params, name);
        if (!parse_int(text, number)) {
            return "viewport_dump needs a decimal integer after --" + std::string(name) + ", got '" + text +
                   "' (a frame is a whole number); nothing was done";
        }
        if (number < 0) {
            return "viewport_dump does not take a negative --" + std::string(name) +
                   " (the frame to evaluate"
                   " from and the frame to show both start at 0), got '" +
                   text + "'; nothing was done";
        }
        if (number > 2147483647LL) {
            return "viewport_dump cannot take --" + std::string(name) + " " + text +
                   ": it does not fit in a frame number; nothing was done";
        }
        if (std::string(name) == "start")
            request.start_frame = static_cast<int>(number);
        else
            request.frame = static_cast<int>(number);
    }
    if (request.frame < request.start_frame) {
        return "viewport_dump cannot show frame " + std::to_string(request.frame) + " which is before --start " +
               std::to_string(request.start_frame) +
               ": the frame to show has to be evaluated first; nothing"
               " was done";
    }

    if (names(params, "print-vertices") && !value_of(params, "print-vertices").empty()) {
        const std::string text = value_of(params, "print-vertices");
        if (!parse_int(text, number)) {
            return "viewport_dump needs --print-vertices as a decimal integer, got '" + text +
                   "' (how many vertices to write is a whole number); nothing was done";
        }
        if (number < 0) {
            return "viewport_dump does not take a negative --print-vertices (0 already means all of them),"
                   " got '" +
                   text + "'; nothing was done";
        }
        if (number > 2147483647LL) {
            return "viewport_dump cannot take --print-vertices " + text +
                   ": it does not fit in a vertex count; nothing was done";
        }
        request.print_vertices = static_cast<int>(number);
    }

    if (names(params, "viewport-size") && !value_of(params, "viewport-size").empty()) {
        const std::string text = value_of(params, "viewport-size");
        int width = 0;
        int height = 0;
        if (!parse_viewport_size(text, width, height)) {
            return "viewport_dump needs --viewport-size as decimal integers in WxH form, both sides above zero"
                   " and neither side above " +
                   std::to_string(gui::kMaxScreenshotSide) + " (for example 1280x800), got '" + text +
                   "'; nothing was done";
        }
        request.width = width;
        request.height = height;
    }

    Switch bones = Switch::Off;
    if (names(params, "bones")) {
        if (!parse_switch_or_default(value_of(params, "bones"), Switch::Off, &bones)) {
            return std::string("viewport_dump takes ") + switch_expectation() + " for --bones, and '" +
                   value_of(params, "bones") + "' is not one of them; nothing was done";
        }
    }
    request.bones = bones == Switch::On;
    if (names(params, "bones-model") && !value_of(params, "bones-model").empty()) {
        const std::string text = value_of(params, "bones-model");
        if (!parse_int(text, number)) {
            return "viewport_dump needs --bones-model as a decimal integer, got '" + text + "'; nothing was done";
        }
        if (number < 0) {
            return "viewport_dump does not take a negative --bones-model (instances are numbered from 0), got '" +
                   text + "'; nothing was done";
        }
        request.bones_model = static_cast<std::size_t>(number);
    }

    const char *env_backend = mmdm::environment("MMDM_RHI_BACKEND");
    const std::string env_name = env_backend == nullptr ? std::string() : std::string(env_backend);
    const std::string cli_name = value_of(params, "backend");
    const bool cli_given = names(params, "backend");
    const bool cli_accepted = !cli_given || backend_accepted(cli_name);
    const bool env_accepted = env_backend == nullptr || backend_accepted(env_name);
    if (cli_given && !cli_accepted) {
        return "viewport_dump cannot take --backend " + cli_name + ": it accepts " + accepted_backends_text() +
               ", and a misspelled name is never quietly turned into the default one; nothing was done";
    }
    if (!env_accepted) {
        return "viewport_dump cannot read $MMDM_RHI_BACKEND='" + env_name + "': it accepts " +
               accepted_backends_text() +
               ", and a misspelled name is never quietly turned into the default one; nothing was done";
    }
    if (cli_given && env_backend != nullptr && lower(cli_name) != lower(env_name)) {
        return "viewport_dump cannot take --backend " + cli_name + " together with $MMDM_RHI_BACKEND='" + env_name +
               "': neither source is allowed to win by guessing, so give only one of them (" +
               accepted_backends_text() + "); nothing was done";
    }
    if (cli_given) {
        backend_note = "requested_backend=" + lower(cli_name) + " (the --backend parameter)";
    } else if (env_backend != nullptr) {
        backend_note = "requested_backend=" + lower(env_name) + " ($MMDM_RHI_BACKEND)";
    }
    return {};
}

bool write_report(const std::string &path, const std::string &text, std::string *problem) {
    std::string error;
    if (!gui::timeline_detail::write_binary_file(path, text.data(), text.size(), &error)) {
        *problem = "viewport_dump: " + error;
        return false;
    }
    std::error_code fs_error;
    const auto on_disk = std::filesystem::file_size(std::filesystem::u8path(path), fs_error);
    if (fs_error || on_disk != text.size()) {
        *problem =
            "viewport_dump wrote '" + path + "' but the product on disk is " +
            (fs_error ? std::string("unreadable (" + fs_error.message() + ")") : std::to_string(on_disk) + " bytes") +
            " while the report it wrote is " + std::to_string(text.size()) + " bytes";
        return false;
    }
    return true;
}

std::string scene_summary(const ViewportScene &scene) {
    std::size_t vertices = 0;
    std::size_t triangles = 0;
    for (const gui::ViewportInstanceData &data : scene.instances) {
        vertices += data.vertex_count;
        triangles += data.triangle_count;
    }
    return "frame=" + std::to_string(scene.frame) + " camera_source=" + scene.camera_source +
           " instances=" + std::to_string(scene.instances.size()) + " vertices=" + std::to_string(vertices) +
           " triangles=" + std::to_string(triangles) + " identity=" + scene.identity +
           " asset_parses=" + std::to_string(model_parses()) +
           " asset_geometry_hits=" + std::to_string(scene.asset_geometry_hits);
}

}

Operator make_viewport_dump_operator() {
    Operator op{"viewport_dump", {kWayExecute, false, false, OperatorVisibility::Internal, true}};
    op.summary = "assemble the viewport's scene headlessly and write it as one JSON report: the camera parameters and"
                 " its matrices, each instance's transform and matrix, its vertex and triangle counts, the vertex"
                 " values, and the sha256 of the bytes that get uploaded; the answer names the file it wrote (path,"
                 " bytes, sha256) instead of carrying the report";
    op.params = {
        {"output", true, "where that JSON is written", "", ParamType::Text},
        {"camera", false, "a camera VMD, optional; it wins over the camera track inside motion", "", ParamType::Text},
        {"frame", false, "the frame to show (default 0)", "", ParamType::Integer},
        {"instances", false, instances_help(), "", ParamType::Text},
        {"print-vertices", false, print_vertices_help(), "", ParamType::Integer},
        {"backend", false, backend_help(), "", ParamType::Text},
        {"model", false,
         "the model (.pmx) the geometry comes from; the evaluator's own skinning produces every vertex,"
         " normal and bone position this run reports. This reading needs it: with no model there is"
         " nothing to assemble",
         "", ParamType::Text},
        {"motion", false, "the motion (.vmd) to play; a camera track inside it is the camera source too", "",
         ParamType::Text},
        {"start", false, start_help(), "", ParamType::Integer},
        {"viewport-size", false, viewport_size_help(), "", ParamType::Text},
        {"bones", false,
         "draw the bone overlay this run reports the facts of (default off); it says which instance the layer's"
         " bones come from and how many it drew",
         "", ParamType::Switch},
        {"bones-model", false,
         "which of the two instances the bone overlay's bones come from (default 0); this reading assembles two"
         " instances of one model, so an index outside 0..1 is refused by name instead of being read as 0",
         "", ParamType::Integer},
    };
    op.execute = [](const Params &params) -> OperatorResult {
        OperatorResult result;
        const auto output = params.find("output");
        if (output == params.end() || output->second.empty()) {
            result.refuse("viewport_dump requires --output <file>");
            return result;
        }
        ViewportSceneRequest request;
        std::string backend_note;
        if (const std::string problem = request_from_params(params, request, backend_note); !problem.empty()) {
            result.refuse(problem);
            return result;
        }
        if (!backend_note.empty()) {
            result.log.push_back(log_line(LogLevel::Info, "viewport_dump: " + backend_note +
                                                              " (this reading creates no render backend, so the"
                                                              " name decides nothing but whether it is one of the"
                                                              " accepted ones)"));
        }

        const ViewportScene scene = gui::build_viewport_scene(request);
        for (const std::string &line : scene.log)
            result.log.push_back(line);
        if (!scene.ok) {
            if (!scene.error.empty())
                result.log.push_back(log_line(LogLevel::Fail, scene.error));
            result.log.push_back(log_line(LogLevel::Fail,
                                          "viewport_dump: the data path cannot be built (the reason is named"
                                          " above)"));
            result.ok = false;
            return result;
        }

        const std::string json = gui::viewport_scene_json(scene, request);
        std::string write_problem;
        if (!write_report(output->second, json, &write_problem)) {
            result.log.push_back(log_line(LogLevel::Fail, write_problem));
            result.ok = false;
            return result;
        }
        const long long bytes = static_cast<long long>(json.size());
        const std::string digest = sha256_of_text(json);
        OperatorOutput product;
        product.role = "viewport_dump";
        product.path = output->second;
        product.bytes = bytes;
        product.sha256 = digest;
        result.outputs.push_back(product);

        char summary[1024];
        std::snprintf(summary, sizeof(summary), "viewport dump: wrote '%s' (%lld bytes, sha256 %s) | %s",
                      output->second.c_str(), bytes, digest.c_str(), scene_summary(scene).c_str());
        result.log.push_back(log_line(LogLevel::Ok, summary));
        result.ok = true;
        return result;
    };
    return op;
}

}
