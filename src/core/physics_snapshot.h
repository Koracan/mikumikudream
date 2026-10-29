#pragma once

#include "core/scene.h"

#include <array>
#include <vector>

namespace mmdm {

// A btTransform's own numbers: the 3x3 basis and the origin. A transform taken through a quaternion and back is
// off by an ulp, and an ulp is enough to make two worlds differ.
struct PhysicsTransformSnapshot {
    Vec3 position;
    std::array<float, 9> basis = {{1.0f, 0.0f, 0.0f, 0.0f, 1.0f, 0.0f, 0.0f, 0.0f, 1.0f}};
};

struct PhysicsBodySnapshot {
    PhysicsTransformSnapshot world;
    PhysicsTransformSnapshot interpolation;
    Vec3 linear_velocity;
    Vec3 angular_velocity;
    Vec3 interpolation_linear_velocity;
    Vec3 interpolation_angular_velocity;
    Vec3 total_force;
    Vec3 total_torque;
    Vec3 gravity;
    int activation_state = 0;
    double deactivation_time = 0.0;
    float friction = 0.0f;
    float restitution = 0.0f;
    float linear_damping = 0.0f;
    float angular_damping = 0.0f;
    float linear_sleeping_threshold = 0.0f;
    float angular_sleeping_threshold = 0.0f;
    float ccd_swept_sphere_radius = 0.0f;
    float ccd_motion_threshold = 0.0f;
    float hit_fraction = 1.0f;
    bool active = false;
    bool has_motion_state = false;
    PhysicsTransformSnapshot motion_state;
};

struct PhysicsConstraintSnapshot {
    float applied_impulse = 0.0f;
};

// A persistent manifold's contact points: the numbers the solver warm-starts from. A world that is kept keeps the
// manifold objects themselves, so putting the numbers back in is all a rewind needs.
struct PhysicsContactPointSnapshot {
    Vec3 local_point_a;
    Vec3 local_point_b;
    Vec3 position_world_on_a;
    Vec3 position_world_on_b;
    Vec3 normal_world_on_b;
    Vec3 lateral_friction_dir1;
    Vec3 lateral_friction_dir2;
    float distance = 0.0f;
    float combined_friction = 0.0f;
    float combined_restitution = 0.0f;
    int part_id0 = 0;
    int part_id1 = 0;
    int index0 = 0;
    int index1 = 0;
    float applied_impulse = 0.0f;
    bool lateral_friction_initialized = false;
    float applied_impulse_lateral1 = 0.0f;
    float applied_impulse_lateral2 = 0.0f;
    float contact_motion1 = 0.0f;
    float contact_motion2 = 0.0f;
    float contact_cfm1 = 0.0f;
    float contact_cfm2 = 0.0f;
    int lifetime = 0;
};

struct PhysicsManifoldSnapshot {
    // The two bodies as the world knows them: indices into the bindings, in the order the manifold lists them.
    std::size_t body_a = 0;
    std::size_t body_b = 0;
    // The solver walks the points from here on: it is part of what the last step left behind.
    int index1a = 0;
    std::vector<PhysicsContactPointSnapshot> points;
};

// The broadphase keeps its own bookkeeping across frames: how far the pair cleanup got, how many pairs are left
// to look at, and which stage the deferred work stands on. Those numbers decide what the next step sees.
struct PhysicsBroadphaseSnapshot {
    int stage_current = 0;
    int fixed_updates = 0;
    int dynamic_updates = 0;
    int cleanup_updates = 0;
    int new_pairs = 0;
    int fixed_left = 0;
    unsigned updates_call = 0;
    unsigned updates_done = 0;
    float updates_ratio = 1.0f;
    int pid = 0;
    int cid = 0;
    int gid = 0;
    bool deferred_collide = true;
    bool need_cleanup = false;
};

// One broadphase pair, in the order the pair cache walks them. The pair owns the collision algorithm and the
// algorithm owns the manifold, so a pair that is missing puts a manifold in another place of the solver's walk.
struct PhysicsPairSnapshot {
    // Indices into the bindings; bindings.size() is the ground.
    std::size_t body_a = 0;
    std::size_t body_b = 0;
    bool has_algorithm = false;
};

// One broadphase proxy: where its bounding box stands. The staged lists decide which proxies are re-collided this
// frame, so they are part of what the next step sees.
struct PhysicsProxySnapshot {
    std::size_t body = 0;
    int stage = 0;
    Vec3 aabb_min;
    Vec3 aabb_max;
    Vec3 leaf_min;
    Vec3 leaf_max;
};

// One node of one of the broadphase's two trees, depth first from the root (node 0 is the root). A leaf names the
// body whose proxy it is; an internal node names its two children and the box they cover.
struct PhysicsTreeNodeSnapshot {
    int child0 = -1;
    int child1 = -1;
    int leaf_body = -1;
    Vec3 min;
    Vec3 max;
};

struct PhysicsTreeSnapshot {
    std::vector<PhysicsTreeNodeSnapshot> nodes;
    // The tree optimizes one node per frame, walking this counter: two worlds that stand on another node of the
    // walk are two shapes after a few frames.
    int lookahead = 0;
    unsigned optimization_cursor = 0;
};

struct PhysicsWorldSnapshot {
    PhysicsBroadphaseSnapshot broadphase;
    std::vector<PhysicsBodySnapshot> bodies;
    std::vector<PhysicsConstraintSnapshot> constraints;
    std::vector<PhysicsManifoldSnapshot> manifolds;
    std::vector<PhysicsPairSnapshot> pairs;
    std::vector<PhysicsProxySnapshot> proxies;
    // The dynamic and the fixed tree of the broadphase. Their shape and their boxes are history: which overlapping
    // leaf pairs a walk reports this frame, and how many, depends on them.
    PhysicsTreeSnapshot dynamic_tree;
    PhysicsTreeSnapshot fixed_tree;
    // The broadphase's stage lists, in the order each list is walked: indices into proxies.
    std::vector<std::vector<std::size_t>> stage_lists;
    // The pose channel the frame wrote back into: the next begin_frame seeds its bones from it, so it belongs to
    // the state of this frame as much as the bodies do.
    std::vector<std::vector<BonePoseSample>> channel;
    std::vector<std::vector<PhysicsTransformSnapshot>> bone_pose;
    std::vector<std::vector<char>> driven_position;
    std::vector<std::vector<char>> driven_rotation;
    long long steps = 0;
    long long steps_at_frame_begin = 0;
    FrameIndex frame = -1;
};

// How many bytes one snapshot of this world holds, by the part of the world it is. The numbers are the storage the
// snapshot itself asks for, not the process' heap.
struct PhysicsSnapshotBytes {
    long long bodies = 0;
    long long constraints = 0;
    long long manifolds = 0;
    long long pairs = 0;
    long long proxies = 0;
    long long trees = 0;
    long long pose = 0;

    long long total() const { return bodies + constraints + manifolds + pairs + proxies + trees + pose; }
};

// What the world itself says about the snapshots it keeps: how far apart two of them are, how many it holds and
// how often one was taken or put back.
struct PhysicsSnapshotReadings {
    int interval = 0;
    int count = 0;
    FrameIndex oldest_frame = -1;
    FrameIndex newest_frame = -1;
    long long captures = 0;
    long long restores = 0;
    FrameIndex last_restored_frame = -1;
    // The size and the wall clock are only measured while the contact-lifecycle state set is on: a snapshot without
    // it holds another state, so its size would answer another question.
    bool measured = false;
    PhysicsSnapshotBytes bytes_last;
    long long bytes_retained = 0;
    double capture_ms_last = 0.0;
    double capture_ms_total = 0.0;
    double restore_ms_last = 0.0;
    double restore_ms_total = 0.0;
};

}
