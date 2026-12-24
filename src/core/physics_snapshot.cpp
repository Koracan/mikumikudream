module;

#include <array>
#include <cstddef>
#include <string>
#include <vector>

#include <cstring>
#include <utility>

module mmdm.physics;

import mmdm.merkle;
import mmdm.types;

namespace mmdm {
namespace {

void write_double(CanonicalBytes &out, double value) {
    std::uint64_t bits = 0;
    std::memcpy(&bits, &value, sizeof(bits));
    out.u64(bits);
}

void write_transform(CanonicalBytes &out, const PhysicsTransformSnapshot &value) {
    out.vec3(value.position);
    for (float element : value.basis)
        out.f32(element);
}

void write_body(CanonicalBytes &out, const PhysicsBodySnapshot &value) {
    write_transform(out, value.world);
    write_transform(out, value.interpolation);
    out.vec3(value.linear_velocity);
    out.vec3(value.angular_velocity);
    out.i64(value.activation_state);
    out.f32(value.deactivation_time);
}

void write_settling(CanonicalBytes &out, const PhysicsSettlingReport &value) {
    out.i64(value.blend_steps);
    out.i64(value.hold_steps);
    out.i64(value.steps);
    out.i64(value.dynamic_bodies);
    out.f32(value.max_linear_velocity);
    out.f32(value.max_angular_velocity);
    out.f32(value.max_step_displacement);
}

void write_family(CanonicalBytes &out, const JointBoxFamily &value) {
    out.i64(value.judged);
    out.i64(value.violating);
    write_double(out, value.worst_excess);
    out.text(value.worst_joint);
    out.i64(value.worst_axis);
}

void write_boxes(CanonicalBytes &out, const JointBoxSnapshot &value) {
    write_family(out, value.translation);
    write_family(out, value.angular);
}

void write_state(CanonicalBytes &out, const std::vector<PhysicsBodySnapshot> &bodies, FrameIndex frame,
                 FrameIndex seed_frame, long long steps, long long steps_at_frame_begin,
                 const PhysicsSettlingReport &settling, bool preroll_end_recorded,
                 const JointBoxSnapshot &preroll_end_boxes, bool start_frame_recorded,
                 const JointBoxSnapshot &start_frame_boxes) {
    out.i64(frame);
    out.i64(seed_frame);
    out.i64(steps);
    out.i64(steps_at_frame_begin);
    write_settling(out, settling);
    out.flag(preroll_end_recorded);
    write_boxes(out, preroll_end_boxes);
    out.flag(start_frame_recorded);
    write_boxes(out, start_frame_boxes);
    out.size(bodies.size());
    for (const PhysicsBodySnapshot &body : bodies)
        write_body(out, body);
}

}

WorldState::WorldState(std::vector<PhysicsBodySnapshot> bodies, FrameIndex frame, FrameIndex seed_frame,
                       long long steps, long long steps_at_frame_begin, PhysicsSettlingReport settling,
                       bool preroll_end_recorded, JointBoxSnapshot preroll_end_boxes, bool start_frame_recorded,
                       JointBoxSnapshot start_frame_boxes)
    : bodies_(std::move(bodies)), frame_(frame), seed_frame_(seed_frame), steps_(steps),
      steps_at_frame_begin_(steps_at_frame_begin), settling_(std::move(settling)),
      preroll_end_recorded_(preroll_end_recorded), preroll_end_boxes_(std::move(preroll_end_boxes)),
      start_frame_recorded_(start_frame_recorded), start_frame_boxes_(std::move(start_frame_boxes)) {
    CanonicalBytes bytes;
    write_state(bytes, bodies_, frame_, seed_frame_, steps_, steps_at_frame_begin_, settling_, preroll_end_recorded_,
                preroll_end_boxes_, start_frame_recorded_, start_frame_boxes_);
    identity_ = merkle_identity("physics-world-state", nullptr, 0, bytes.value());
    bytes_ = bytes.value().size();
}

}
