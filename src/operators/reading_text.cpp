#include "operators/reading_text.h"

#include "core/display_options.h"
#include "io/json_writer.h"
#include "io/text_spelling.h"
#include "session/app_state.h"

#include <cmath>

namespace mmdm {
namespace operators {

namespace {

std::string truth(bool value) { return value ? "true" : "false"; }

std::string field(const char *name, const std::string &written) { return json::quote(name) + ":" + written; }

std::string joined(const std::string &left, const std::string &right) {
    return left.empty() ? right : left + "," + right;
}

std::string vector_text(const double *values, std::size_t count) {
    std::string out = "[";
    for (std::size_t at = 0; at < count; at++)
        out += (at == 0 ? "" : ",") + json::number(values[at]);
    return out + "]";
}

std::string pose_cell(const PoseReading &pose) {
    const double translation[3] = {pose.tx, pose.ty, pose.tz};
    const double rotation[4] = {pose.rx, pose.ry, pose.rz, pose.rw};
    std::string body = field("ok", truth(pose.ok));
    body = joined(body, field("frame", json::integer(pose.frame)));
    body = joined(body, field("bone", json::integer(pose.bone)));
    body = joined(body, field("bone_name", json::quote(pose.bone_name)));
    body = joined(body, field("translation", vector_text(translation, 3)));
    body = joined(body, field("rotation", vector_text(rotation, 4)));
    body = joined(body, field("can_translate", truth(pose.can_translate)));
    body = joined(body, field("can_rotate", truth(pose.can_rotate)));
    body = joined(body, field("problem", json::quote(pose.problem)));
    return "{" + body + "}";
}

std::string morph_cell(const MorphWeightReading &morph) {
    std::string body = field("ok", truth(morph.ok));
    body = joined(body, field("selected", truth(morph.selected)));
    body = joined(body, field("index", json::integer(morph.index)));
    body = joined(body, field("morph", json::quote(morph.morph)));
    body = joined(body, field("frame", json::integer(morph.frame)));
    body = joined(body, field("weight", json::number(morph.weight)));
    body = joined(body, field("problem", json::quote(morph.problem)));
    return "{" + body + "}";
}

std::string framing_cell(const CameraFramingReading &camera) {
    const double look_at[3] = {camera.look_at.x, camera.look_at.y, camera.look_at.z};
    const double rotation[4] = {camera.rotation.x, camera.rotation.y, camera.rotation.z, camera.rotation.w};
    std::string body = field("selected", truth(camera.selected));
    body = joined(body, field("frame", json::integer(camera.frame)));
    body = joined(body, field("source", json::quote(camera.source)));
    body = joined(body, field("look_at", vector_text(look_at, 3)));
    body = joined(body, field("rotation", vector_text(rotation, 4)));
    body = joined(body, field("distance", json::number(camera.distance)));
    body = joined(body, field("fov_degrees", json::number(camera.fov_degrees)));
    body = joined(body, field("perspective", truth(camera.perspective)));
    return "{" + body + "}";
}

std::string candidate_cell(const values::GizmoHitCandidate &candidate) {
    const double screen_a[2] = {candidate.screen_a.x, candidate.screen_a.y};
    const double screen_b[2] = {candidate.screen_b.x, candidate.screen_b.y};
    std::string body = field("handle", json::quote(candidate.name));
    body = joined(body, field("screen_a", vector_text(screen_a, 2)));
    body = joined(body, field("screen_b", vector_text(screen_b, 2)));
    body = joined(body, field("radius", json::number(candidate.radius)));
    body = joined(body, field("degenerate", truth(candidate.degenerate)));
    return "{" + body + "}";
}

std::string family_cell(const values::GizmoHandleGeometry &family) {
    std::string candidates;
    for (const values::GizmoHitCandidate &candidate : family.candidates)
        candidates = joined(candidates, candidate_cell(candidate));
    const double pivot_screen[2] = {family.pivot_screen.x, family.pivot_screen.y};
    std::string body = field("ok", truth(family.ok));
    body = joined(body, field("error", json::quote(family.error)));
    body = joined(body, field("mode", json::quote(values::gizmo_handle_mode_name(family.mode))));
    body = joined(body, field("width", json::integer(family.width)));
    body = joined(body, field("height", json::integer(family.height)));
    body = joined(body, field("pivot_screen", vector_text(pivot_screen, 2)));
    body = joined(body, field("degenerate_count", json::integer(family.degenerate_count)));
    body = joined(body, field("candidates", "[" + candidates + "]"));
    return "{" + body + "}";
}

std::string frames_json(const std::vector<FrameIndex> &frames) {
    std::string out = "[";
    for (std::size_t index = 0; index < frames.size(); ++index) {
        if (index != 0)
            out += ",";
        out += json::integer(frames[index]);
    }
    return out + "]";
}

std::string strings_json(const std::vector<std::string> &values) {
    std::string out = "[";
    for (std::size_t index = 0; index < values.size(); ++index) {
        if (index != 0)
            out += ",";
        out += json::quote(values[index]);
    }
    return out + "]";
}

//   The morph row's own cell: yes, no, or null for a row that is not a morph row.
std::string picture_json(values::MorphPicture picture) {
    switch (picture) {
    case values::MorphPicture::Changes:
        return "true";
    case values::MorphPicture::DoesNotChange:
        return "false";
    case values::MorphPicture::NotAMorph:
        break;
    }
    return "null";
}

std::string row_json(const values::Row &row) {
    std::string body = field("identity", json::quote(row.identity.text()));
    body = joined(body, field("kind", json::quote(values::row_kind_name(row.identity.kind))));
    body = joined(body, field("name", json::quote(row.name)));
    body = joined(body, field("level", json::integer(row.level)));
    body = joined(body, field("parent", json::quote(row.parent)));
    body = joined(body, field("special", truth(row.special)));
    body = joined(body, field("changes_the_picture", picture_json(row.picture)));
    body = joined(body, field("key_frames", frames_json(row.key_frames)));
    return "{" + body + "}";
}

}

namespace {

const float *colour_of_a_handle(values::GizmoHandle handle) {
    switch (handle) {
    case values::GizmoHandle::TranslateX:
    case values::GizmoHandle::RotateX:
        return cpu_render::kAxisXColour;
    case values::GizmoHandle::TranslateY:
    case values::GizmoHandle::RotateY:
        return cpu_render::kAxisYColour;
    case values::GizmoHandle::TranslateZ:
    case values::GizmoHandle::RotateZ:
        return cpu_render::kAxisZColour;
    case values::GizmoHandle::TranslateYZ:
    case values::GizmoHandle::TranslateZX:
    case values::GizmoHandle::TranslateXY:
    case values::GizmoHandle::RotateView:
        break;
    }
    return cpu_render::kHandleViewColour;
}

HandleWire a_wire_between(float from_x, float from_y, float to_x, float to_y, const float *colour) {
    HandleWire wire;
    wire.from = vec3(from_x, from_y, 0.0f);
    wire.to = vec3(to_x, to_y, 0.0f);
    wire.colour[0] = colour[0];
    wire.colour[1] = colour[1];
    wire.colour[2] = colour[2];
    return wire;
}

void append_family(const values::GizmoHandleGeometry &family, bool it_turns, std::vector<HandleWire> *wires) {
    if (!family.ok)
        return;
    for (const values::GizmoHitCandidate &candidate : family.candidates) {
        if (candidate.degenerate)
            continue;
        const float *colour = colour_of_a_handle(candidate.handle);
        if (candidate.radius > 0.0f) {
            constexpr int kRingSegments = 48;
            constexpr float kTurn = 2.0f * kPi;
            float previous_x = candidate.screen_a.x + candidate.radius;
            float previous_y = candidate.screen_a.y;
            for (int at = 1; at <= kRingSegments; at++) {
                const float angle = kTurn * static_cast<float>(at) / static_cast<float>(kRingSegments);
                const float x = candidate.screen_a.x + candidate.radius * std::cos(angle);
                const float y = candidate.screen_a.y + candidate.radius * std::sin(angle);
                wires->push_back(a_wire_between(previous_x, previous_y, x, y, colour));
                previous_x = x;
                previous_y = y;
            }
            continue;
        }
        wires->push_back(a_wire_between(candidate.screen_a.x, candidate.screen_a.y, candidate.screen_b.x,
                                        candidate.screen_b.y, colour));
        if (it_turns)
            continue;
        const float tip_x = candidate.screen_b.x;
        const float tip_y = candidate.screen_b.y;
        const float reach = cpu_render::kHandleTipPixels;
        wires->push_back(a_wire_between(tip_x - reach, tip_y - reach, tip_x + reach, tip_y - reach, colour));
        wires->push_back(a_wire_between(tip_x + reach, tip_y - reach, tip_x + reach, tip_y + reach, colour));
        wires->push_back(a_wire_between(tip_x + reach, tip_y + reach, tip_x - reach, tip_y + reach, colour));
        wires->push_back(a_wire_between(tip_x - reach, tip_y + reach, tip_x - reach, tip_y - reach, colour));
    }
}

}

std::vector<HandleWire> handle_wires(const HandlesReading &handles) {
    std::vector<HandleWire> wires;
    append_family(handles.translate, false, &wires);
    append_family(handles.rotate, true, &wires);
    return wires;
}

}
}
