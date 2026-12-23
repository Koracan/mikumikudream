#include "operators/reading_text.h"

#include "core/display_options.h"

#include <cmath>

namespace mmdm {
namespace operators {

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
    case values::GizmoHandle::TranslateView:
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
