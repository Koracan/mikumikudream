#include "io/json_writer.h"
#include "operators/registry.h"
#include "report/digest.h"
#include "session/gizmo_session.h"
#include "session/screenshot_limits.h"
#include "session/timeline_internal.h"

#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <string>
#include <system_error>
#include <vector>

namespace mmdm {
namespace {

using gui::GizmoOp;
using gui::GizmoRun;
using gui::GizmoSessionRequest;
using gui::gizmo_op_syntax_text;
using gui::gizmo_run_json;
using gui::gizmo_run_summary;
using gui::kEditOperatorName;
using gui::kPreviewExport;
using gui::kPreviewRealTime;
using gui::parse_gizmo_op;
using gui::run_gizmo_session;
using gui::WorldStartPoint;
using gui::world_start_point_for;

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

bool parse_float(const std::string &text, float &out) {
    if (text.empty())
        return false;
    char *end = nullptr;
    const float value = std::strtof(text.c_str(), &end);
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

std::vector<std::string> split_lines(const std::string &text) {
    std::vector<std::string> out;
    std::size_t begin = 0;
    while (begin <= text.size()) {
        const std::size_t newline = text.find('\n', begin);
        out.push_back(text.substr(begin, newline == std::string::npos ? std::string::npos : newline - begin));
        if (newline == std::string::npos)
            break;
        begin = newline + 1;
    }
    return out;
}

bool parse_viewport_size(const std::string &text, int *width, int *height, std::string *why) {
    const auto refuse = [&](const std::string &detail) {
        *why = "gizmo_dump --viewport-size " + text + ": " + detail;
        return false;
    };
    const std::string shape = "decimal integers in WxH form (for example 1280x800)";
    std::size_t separator = std::string::npos;
    int separators = 0;
    for (std::size_t i = 0; i < text.size(); i++) {
        if (text[i] != 'x' && text[i] != 'X')
            continue;
        separator = i;
        separators++;
    }
    if (separators != 1 || separator == 0 || separator + 1 == text.size()) {
        return refuse(shape);
    }
    long long parsed_width = 0;
    long long parsed_height = 0;
    if (!parse_int(text.substr(0, separator), parsed_width) || !parse_int(text.substr(separator + 1), parsed_height)) {
        return refuse(shape);
    }
    if (parsed_width <= 0 || parsed_height <= 0) {
        return refuse("width and height must both be > 0 (0 and negatives cannot produce a picture)");
    }
    if (parsed_width > gui::kMaxScreenshotSide || parsed_height > gui::kMaxScreenshotSide) {
        return refuse("the upper bound is " + std::to_string(gui::kMaxScreenshotSide) +
                      " (anything larger is usually a typo'd zero)");
    }
    *width = static_cast<int>(parsed_width);
    *height = static_cast<int>(parsed_height);
    return true;
}

std::string request_from_params(const Params &params, GizmoSessionRequest &request) {
    //   这一份读数要交"笔之前 / 笔之后"那一对上传字节，所以它点名要这份证据。
    request.upload_evidence = true;
    if (names(params, "op")) {
        for (const std::string &text : split_lines(value_of(params, "op"))) {
            GizmoOp op;
            std::string why;
            if (!parse_gizmo_op(text, &op, &why)) {
                return "gizmo_dump --op " + text + ": " + why + " (syntax: " + gizmo_op_syntax_text() +
                       "); nothing was done";
            }
            request.ops.push_back(op);
        }
    }
    if (names(params, "radius")) {
        const std::string text = value_of(params, "radius");
        if (!parse_float(text, request.radius) || !(request.radius > 0.0f)) {
            return "gizmo_dump needs a number above zero after --radius, got '" + text + "'; nothing was done";
        }
    }
    if (names(params, "preview")) {
        const std::string text = value_of(params, "preview");
        WorldStartPoint point = WorldStartPoint::StartFrame;
        if (!world_start_point_for(text, &point)) {
            return "gizmo_dump needs --preview " + std::string(kPreviewExport) + " or " + kPreviewRealTime +
                   " (the two starting points of the world), got '" + text + "'; nothing was done";
        }
        request.preview = text;
    }
    if (names(params, "model"))
        request.model_path = value_of(params, "model");
    if (names(params, "motion"))
        request.motion_path = value_of(params, "motion");
    if (names(params, "profile"))
        request.profile = value_of(params, "profile");
    if (names(params, "ik-graph"))
        request.ik_graph_path = value_of(params, "ik-graph");
    if (names(params, "start") || names(params, "end") || names(params, "frame") || names(params, "substeps")) {
        for (const char *const name : {"start", "end", "frame", "substeps"}) {
            if (!names(params, name))
                continue;
            const std::string text = value_of(params, name);
            long long number = 0;
            if (!parse_int(text, number)) {
                return "gizmo_dump needs a decimal integer after --" + std::string(name) + ", got '" + text +
                       "'; nothing was done";
            }
            if (std::string(name) == "start")
                request.start_frame = static_cast<int>(number);
            if (std::string(name) == "end")
                request.end_frame = static_cast<int>(number);
            if (std::string(name) == "frame")
                request.frame = static_cast<int>(number);
            if (std::string(name) == "substeps")
                request.substeps = static_cast<int>(number);
        }
    }
    if (names(params, "viewport-size")) {
        std::string why;
        if (!parse_viewport_size(value_of(params, "viewport-size"), &request.width, &request.height, &why)) {
            return why + "; nothing was done";
        }
    }
    if (!names(params, "frame"))
        request.frame = request.start_frame;
    if (request.start_frame < 0) {
        return "gizmo_dump does not take a negative --start (frames are whole frames), got " +
               std::to_string(request.start_frame) + "; nothing was done";
    }
    return {};
}

bool write_product(const std::string &path, const std::string &text, const char *what, std::string *problem) {
    std::string error;
    if (!gui::timeline_detail::write_binary_file(path, text.data(), text.size(), &error)) {
        *problem = std::string("gizmo_dump: ") + error;
        return false;
    }
    std::error_code fs_error;
    const auto on_disk = std::filesystem::file_size(std::filesystem::u8path(path), fs_error);
    if (fs_error || on_disk != text.size()) {
        *problem =
            std::string("gizmo_dump wrote '") + path + "' but the " + what + " on disk is " +
            (fs_error ? std::string("unreadable (" + fs_error.message() + ")") : std::to_string(on_disk) + " bytes") +
            " while the report it wrote is " + std::to_string(text.size()) + " bytes";
        return false;
    }
    return true;
}

void push_lines(const std::string &text, std::vector<std::string> &out) {
    for (const std::string &line : split_lines(text)) {
        if (!line.empty())
            out.push_back(line);
    }
}

std::string radius_help() {
    return "bone capsule radius in MMD units (default " + json::number(GizmoSessionRequest().radius) + ")";
}

std::string preview_help() {
    return std::string("which preview this session is in: '") + kPreviewExport +
           "' runs the world continuously from the start frame to the frame asked for (bit-for-bit reproducible;"
           " what delivery and criteria read), '" +
           kPreviewRealTime +
           "' continues from the state it has and no scrub resets it, backwards included (the one you look at)."
           " Not given: the export preview (this run opens its own session: there is no host's live cell to read)";
}

std::string viewport_size_help() {
    char buffer[240];
    const GizmoSessionRequest request;
    std::snprintf(buffer, sizeof(buffer),
                  "the viewport pixels as WxH, both sides above zero (default %dx%d); assembly and picking read"
                  " this one pair",
                  request.width, request.height);
    return std::string(buffer);
}

}

Operator make_gizmo_dump_operator() {
    Operator op{"gizmo_dump", {kWayExecute, false, false, OperatorVisibility::Internal, true}};
    op.summary =
        "run a string of gizmo operators (pick / select / hit / drag / grab / scrub / keypose / setkey / delkey /"
        " undo / redo) over one session with no window and write every result as one JSON report: each operator's"
        " verdict, the bone it picked, its transform digest, the key-space numbers handed to the write-back, the"
        " undo stack and the digests before and after; the answer names the file it wrote (path, bytes, sha256)"
        " instead of carrying the report";
    op.params = {
        {"output", true, "where the JSON report is written", "", ParamType::Text},
        {"ik-graph-out", false,
         "write this session's constraint graph here after the run (refused by name when the session holds no"
         " graph)",
         "", ParamType::Text},
        {"op", true,
         "one gizmo operator; give this parameter again for the next one and they run in the order written; " +
             gizmo_op_syntax_text(),
         "", ParamType::Text, kWaysNotWritten, true},
        {"frame", false, "the frame this run evaluates (default: the start frame)", "", ParamType::Integer},
        {"radius", false, radius_help(), "", ParamType::Number},
        {"preview", false, preview_help(), "", ParamType::Text},
        {"model", false,
         "the model (.pmx) the geometry comes from; the evaluator's own skinning produces every vertex, normal and"
         " bone position this run reports",
         "", ParamType::Text},
        {"motion", false, "the motion (.vmd) to play; a camera track inside it is the session's camera source too", "",
         ParamType::Text},
        {"start", false,
         "the first frame of the range this run evaluates (default: the session request's own start frame)", "",
         ParamType::Integer},
        {"profile", false, "the physics profile by name or path, or none for pure FK/IK with no stepping at all", "",
         ParamType::Text},
        {"substeps", false,
         "physics substeps per frame; not given means the profile's own default, and a profile of none steps"
         " nothing at all",
         "", ParamType::Integer},
        {"end", false, "the last frame of the range (default: the motion's last frame)", "", ParamType::Integer},
        {"ik-graph", false,
         "the constraint graph (.ikgraph) this session holds; without it there is no IK grab takeover", "",
         ParamType::Text},
        {"viewport-size", false, viewport_size_help(), "", ParamType::Text},
    };
    op.execute = [](const Params &params) -> OperatorResult {
        OperatorResult result;
        const auto output = params.find("output");
        if (output == params.end() || output->second.empty()) {
            result.refuse("gizmo_dump requires --output <file>");
            return result;
        }
        GizmoSessionRequest request;
        if (const std::string problem = request_from_params(params, request); !problem.empty()) {
            result.refuse(problem);
            return result;
        }

        const GizmoRun run = run_gizmo_session(request);
        const std::string json = gizmo_run_json(run);
        push_lines(gizmo_run_summary(run), result.log);

        std::string write_problem;
        if (!write_product(output->second, json, "report", &write_problem)) {
            result.log.push_back(log_line(LogLevel::Fail, write_problem));
            result.ok = false;
            return result;
        }
        OperatorOutput product;
        product.role = "gizmo_dump";
        product.path = output->second;
        product.bytes = static_cast<long long>(json.size());
        product.sha256 = sha256_of_text(json);
        result.outputs.push_back(product);
        result.log.push_back(log_line(LogLevel::Info, "gizmo dump: the JSON landed in '" + output->second +
                                                          "' (schema " + std::string(gui::kGizmoSchema) + ")"));
        const auto graph_out = params.find("ik-graph-out");
        if (graph_out != params.end() && !graph_out->second.empty()) {
            if (run.ik_graph_text.empty()) {
                result.log.push_back(log_line(
                    LogLevel::Fail,
                    "gizmo dump: --ik-graph-out named that the constraint graph is to be saved, but this session"
                    " has no graph (--ik-graph was not given) => not one byte was written"));
                result.ok = false;
                return result;
            }
            std::string graph_problem;
            if (!write_product(graph_out->second, run.ik_graph_text, "constraint graph", &graph_problem)) {
                result.log.push_back(log_line(LogLevel::Fail, graph_problem));
                result.ok = false;
                return result;
            }
            OperatorOutput graph;
            graph.role = "ik_graph";
            graph.path = graph_out->second;
            graph.bytes = static_cast<long long>(run.ik_graph_text.size());
            graph.sha256 = run.ik_graph_text_sha256;
            result.outputs.push_back(graph);
            result.log.push_back(log_line(LogLevel::Info, "gizmo dump: the constraint graph of the session (" +
                                                              std::to_string(run.ik_graph_text.size()) +
                                                              " bytes, sha256=" + run.ik_graph_text_sha256 +
                                                              ") landed in '" + graph_out->second + "'"));
        }
        if (!run.ok) {
            result.ok = false;
            if (!run.error.empty())
                result.log.push_back(log_line(LogLevel::Fail, run.error));
            return result;
        }

        char summary[1024];
        std::snprintf(summary, sizeof(summary),
                      "gizmo dump: wrote '%s' (%lld bytes, sha256 %s) | model='%s' frame=%d/%d..%d viewport=%dx%d"
                      " ops=%d write_back_operator=%s preview=%s world_start=%s",
                      output->second.c_str(), static_cast<long long>(json.size()), product.sha256.c_str(),
                      run.model_name.c_str(), run.frame, run.start_frame, run.end_frame, run.width, run.height,
                      static_cast<int>(run.results.size()), kEditOperatorName, run.preview.c_str(),
                      run.world_start.c_str());
        result.log.push_back(log_line(LogLevel::Ok, summary));
        result.ok = true;
        return result;
    };
    return op;
}

}
