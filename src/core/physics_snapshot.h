#pragma once

#include "core/key_types.h"
#include "core/merkle.h"
#include "core/physics_report.h"

#include <array>
#include <cstddef>
#include <vector>

namespace mmdm {

struct PhysicsTransformSnapshot {
    Vec3 position;
    std::array<float, 9> basis = {{1.0f, 0.0f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.0f, 1.0f}};
};

struct PhysicsBodySnapshot {
    PhysicsTransformSnapshot world;
    PhysicsTransformSnapshot interpolation;
    Vec3 linear_velocity;
    Vec3 angular_velocity;
    int activation_state = 1;
    float deactivation_time = 0.0f;
};

class WorldState {
  public:
    WorldState(std::vector<PhysicsBodySnapshot> bodies, FrameIndex frame, FrameIndex seed_frame, long long steps,
               long long steps_at_frame_begin, PhysicsSettlingReport settling, bool preroll_end_recorded,
               JointBoxSnapshot preroll_end_boxes, bool start_frame_recorded, JointBoxSnapshot start_frame_boxes);

    Identity identity() const { return identity_; }
    std::size_t bytes() const { return bytes_; }
    const std::vector<PhysicsBodySnapshot> &bodies() const { return bodies_; }
    FrameIndex frame() const { return frame_; }
    FrameIndex seed_frame() const { return seed_frame_; }
    long long steps() const { return steps_; }
    long long steps_at_frame_begin() const { return steps_at_frame_begin_; }
    const PhysicsSettlingReport &settling() const { return settling_; }
    bool preroll_end_recorded() const { return preroll_end_recorded_; }
    const JointBoxSnapshot &preroll_end_boxes() const { return preroll_end_boxes_; }
    bool start_frame_recorded() const { return start_frame_recorded_; }
    const JointBoxSnapshot &start_frame_boxes() const { return start_frame_boxes_; }

  private:
    std::vector<PhysicsBodySnapshot> bodies_;
    FrameIndex frame_ = -1;
    FrameIndex seed_frame_ = 0;
    long long steps_ = 0;
    long long steps_at_frame_begin_ = 0;
    PhysicsSettlingReport settling_;
    bool preroll_end_recorded_ = false;
    JointBoxSnapshot preroll_end_boxes_;
    bool start_frame_recorded_ = false;
    JointBoxSnapshot start_frame_boxes_;
    Identity identity_;
    std::size_t bytes_ = 0;
};

struct PhysicsSnapshotReadings {
    int count = 0;
    long long bytes_retained = 0;
};

}
