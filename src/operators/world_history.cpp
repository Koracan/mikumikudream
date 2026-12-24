module;
#include "core/editor_camera.h"

#include "core/env.h"
#include "core/evaluation_model_sources.h"
#include "physics/physics_driver.h"
#include "physics/physics_stepper_factory.h"
#include <algorithm>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <iterator>
#include <list>
#include <memory>
#include <string>
#include <string_view>
#include <unordered_map>
#include <utility>
#include <vector>
#include "core/project_value.h"
#include "core/physics_profile.h"
#include "core/physics_stepper.h"
#include "core/pose_set.h"
#include "core/display_options.h"
#include "core/viewport_site.h"
#include <array>
#include <map>
#include "core/camera.h"
#include <deque>
#include "core/physics_report.h"
#include <functional>
#include <span>
#include "core/physics_snapshot.h"
#include "core/gesture_override.h"

module mmdm.operator_values;

import mmdm.cpu_render;
import mmdm.crossings;
import mmdm.edit;
import mmdm.eval;
import mmdm.gizmo;
import mmdm.math;
import mmdm.merkle;
import mmdm.model;
import mmdm.motion;
import mmdm.operator_base;
import mmdm.persistent;
import mmdm.session;
import mmdm.text;
import mmdm.types;

namespace mmdm {
namespace operators {

namespace {

constexpr int kDefaultHistoryInterval = 10;
constexpr std::size_t kDefaultHistoryCapacity = 900;
constexpr std::size_t kMaxLeafEntries = 16;
constexpr long long kMaxLeafBytes = 16LL * 1024 * 1024;
constexpr long long kDefaultHistoryBytesCap = 64LL * 1024 * 1024;

struct IdentityHash {
    std::size_t operator()(const Identity &id) const {
        std::uint64_t hash = 14695981039346656037ULL;
        for (std::uint8_t byte : id.bytes) {
            hash ^= byte;
            hash *= 1099511628211ULL;
        }
        return static_cast<std::size_t>(hash);
    }
};

struct LeafKey {
    Identity configuration;
    Identity edit_version;
    Identity candidate;

    bool operator==(const LeafKey &other) const {
        return configuration == other.configuration && edit_version == other.edit_version &&
               candidate == other.candidate;
    }
};

struct LeafKeyHash {
    std::size_t operator()(const LeafKey &key) const {
        const IdentityHash hash;
        std::size_t value = hash(key.configuration);
        value ^= hash(key.edit_version) + 0x9e3779b97f4a7c15ULL + (value << 6) + (value >> 2);
        value ^= hash(key.candidate) + 0x9e3779b97f4a7c15ULL + (value << 6) + (value >> 2);
        return value;
    }
};

struct ModelConfigKey {
    int model_identity = 0;
    const ModelAsset *asset = nullptr;
    bool has_asset = false;
    std::string path;
    std::uintmax_t size = 0;
    long long modified = 0;

    bool operator==(const ModelConfigKey &other) const {
        return model_identity == other.model_identity && asset == other.asset && has_asset == other.has_asset &&
               path == other.path && size == other.size && modified == other.modified;
    }
};

std::vector<ModelConfigKey> model_config_keys(const std::vector<EvaluationModelSource> &models) {
    std::vector<ModelConfigKey> keys;
    keys.reserve(models.size());
    for (const EvaluationModelSource &model : models) {
        ModelConfigKey key;
        key.model_identity = model.model_identity;
        key.asset = model.asset;
        if (model.asset != nullptr) {
            key.has_asset = true;
            key.path = model.asset->key.path;
            key.size = model.asset->key.size;
            key.modified = model.asset->key.modified;
        }
        keys.push_back(std::move(key));
    }
    return keys;
}

bool same_preroll(const PhysicsPrerollSettings &left, const PhysicsPrerollSettings &right) {
    return left.seed == right.seed && left.blend_steps == right.blend_steps && left.hold_steps == right.hold_steps &&
           left.curve.x1 == right.curve.x1 && left.curve.y1 == right.curve.y1 && left.curve.x2 == right.curve.x2 &&
           left.curve.y2 == right.curve.y2;
}

bool same_profile(const PhysicsProfile &left, const PhysicsProfile &right) {
    if (left.name != right.name || left.frame_rate != right.frame_rate || left.substeps != right.substeps ||
        left.allowed_substeps != right.allowed_substeps || left.erp != right.erp || left.erp2 != right.erp2 ||
        left.origin != right.origin || left.source_path != right.source_path)
        return false;
    if (left.solver.iterations != right.solver.iterations || left.solver.split_impulse != right.solver.split_impulse ||
        left.solver.split_impulse_penetration_threshold != right.solver.split_impulse_penetration_threshold)
        return false;
    if (left.sleeping.linear_threshold != right.sleeping.linear_threshold ||
        left.sleeping.angular_threshold_deg != right.sleeping.angular_threshold_deg ||
        left.sleeping.disable_deactivation != right.sleeping.disable_deactivation)
        return false;
    if (left.additional_damping.enabled != right.additional_damping.enabled ||
        left.additional_damping.factor != right.additional_damping.factor ||
        left.additional_damping.linear_threshold_sqr != right.additional_damping.linear_threshold_sqr ||
        left.additional_damping.angular_threshold_sqr != right.additional_damping.angular_threshold_sqr)
        return false;
    if (left.joints.disable_collisions_between_linked_bodies != right.joints.disable_collisions_between_linked_bodies)
        return false;
    return same_preroll(left.preroll, right.preroll);
}

long long env_positive(const char *name, long long fallback) {
    const char *text = environment(name);
    if (text == nullptr)
        return fallback;
    const long long value = std::atoll(text);
    return value > 0 ? value : fallback;
}

std::vector<WorldWrittenRow> rows_after_write_back(const PoseSet &poses) {
    std::vector<WorldWrittenRow> rows;
    for (std::size_t model = 0; model < poses.size(); model++) {
        const PoseChannel &channel = poses.at(model);
        for (std::size_t bone = 0; bone < channel.bones.size(); bone++) {
            if (!channel.bones[bone].physics_driven)
                continue;
            rows.push_back(WorldWrittenRow{model, bone, channel.bones[bone]});
        }
    }
    return rows;
}

bool seed_reads_master(const PhysicsPrerollSettings &preroll) {
    return preroll.is_on() && preroll.seed != PrerollSeed::RestPose;
}

}

struct WorldHistorySlot::Impl {
    struct StateToken {
        Identity prefix;
        bool root = false;
    };

    struct Node {
        FrameIndex frame = 0;
        std::shared_ptr<const WorldFrameOutput> output;
        std::shared_ptr<const WorldState> checkpoint;
        std::shared_ptr<const WorldState> root_state;
        Identity state_identity;
        bool has_account = false;
        long long steps = 0;
        PhysicsSettlingReport preroll;
        bool output_listed = false;
        bool state_listed = false;
        bool root_listed = false;
        std::list<Identity>::iterator output_it;
        std::list<StateToken>::iterator state_it;
        std::list<StateToken>::iterator root_it;
    };

    struct Leaf {
        Identity configuration;
        Identity edit_version;
        Identity candidate;
        FrameIndex start = 0;
        std::vector<Identity> prefixes;
        long long tracked_bytes = 0;

        long long bytes() const { return static_cast<long long>(sizeof(*this) + prefixes.size() * sizeof(Identity)); }
    };

    std::unique_ptr<PhysicsStepper> stepper;
    Identity stepper_configuration;
    std::shared_ptr<const WorldState> cursor_state;
    Identity cursor_prefix;
    FrameIndex cursor_frame = -1;
    std::unordered_map<const WorldState *, int> state_uses;

    std::unordered_map<Identity, Node, IdentityHash> nodes;
    std::list<Identity> output_lru;
    std::list<StateToken> state_lru;
    long long bytes = 0;

    std::size_t state_interval = kDefaultHistoryInterval;
    std::size_t state_capacity = kDefaultHistoryCapacity;
    std::size_t output_capacity = kDefaultHistoryCapacity * kDefaultHistoryInterval;
    long long bytes_cap = kDefaultHistoryBytesCap;

    std::list<Leaf> leaves;
    std::unordered_map<LeafKey, std::list<Leaf>::iterator, LeafKeyHash> leaf_index;
    long long leaves_bytes = 0;

    bool config_holds = false;
    Identity config_project;
    bool config_physics = false;
    PhysicsPrerollSettings config_preroll;
    std::vector<ModelConfigKey> config_models;
    Identity config_identity;
    FrameIndex config_seed = 0;
    PhysicsProfile config_profile;
    long long config_parses = -1;

    long long builds = 0;
    long long moves = 0;
    long long last_substeps = 0;
    bool last_hit = false;
    long long snapshot_restores = 0;
    long long replayed_frames = 0;
    double elapsed_ms = 0.0;

    bool last_answered = false;
    FrameIndex last_frame = -1;
    Identity last_prefix;
    bool last_state_identity_known = false;
    Identity last_state_identity;
    long long last_steps = 0;
    bool last_has_world = false;
    PhysicsSettlingReport last_preroll;

    Impl() {
        state_interval =
            static_cast<std::size_t>(env_positive("MMDM_PHYSICS_SNAPSHOT_INTERVAL", kDefaultHistoryInterval));
        state_capacity =
            static_cast<std::size_t>(env_positive("MMDM_PHYSICS_SNAPSHOT_CAPACITY", kDefaultHistoryCapacity));
        const long long interval = state_interval == 0 ? 1 : static_cast<long long>(state_interval);
        output_capacity = state_capacity * static_cast<std::size_t>(interval);
        if (output_capacity < 64)
            output_capacity = 64;
        bytes_cap = kDefaultHistoryBytesCap;
    }

    void maybe_erase(std::unordered_map<Identity, Node, IdentityHash>::iterator it) {
        Node &node = it->second;
        if (node.output != nullptr || node.checkpoint != nullptr || node.root_state != nullptr)
            return;
        bytes -= static_cast<long long>(sizeof(Node));
        nodes.erase(it);
    }

    void account_state(const std::shared_ptr<const WorldState> &state) {
        if (state == nullptr)
            return;
        int &uses = state_uses[state.get()];
        if (uses++ == 0)
            bytes += static_cast<long long>(state->bytes());
    }

    void unaccount_state(const std::shared_ptr<const WorldState> &state) {
        if (state == nullptr)
            return;
        auto found = state_uses.find(state.get());
        if (found == state_uses.end())
            return;
        if (--found->second == 0) {
            bytes -= static_cast<long long>(state->bytes());
            state_uses.erase(found);
        }
    }

    void evict_output_front() {
        if (output_lru.empty())
            return;
        const Identity key = output_lru.front();
        output_lru.pop_front();
        auto it = nodes.find(key);
        if (it == nodes.end())
            return;
        Node &node = it->second;
        node.output_listed = false;
        if (node.output != nullptr) {
            bytes -= node.output->bytes();
            node.output.reset();
        }
        maybe_erase(it);
    }

    void evict_state_front() {
        if (state_lru.empty())
            return;
        const StateToken token = state_lru.front();
        state_lru.pop_front();
        auto it = nodes.find(token.prefix);
        if (it == nodes.end())
            return;
        Node &node = it->second;
        if (token.root) {
            node.root_listed = false;
            if (node.root_state != nullptr) {
                unaccount_state(node.root_state);
                node.root_state.reset();
            }
        } else {
            node.state_listed = false;
            if (node.checkpoint != nullptr) {
                unaccount_state(node.checkpoint);
                node.checkpoint.reset();
            }
        }
        maybe_erase(it);
    }

    void prune_outputs() {
        while (output_lru.size() > output_capacity)
            evict_output_front();
    }

    void prune_states() {
        while (state_lru.size() > state_capacity)
            evict_state_front();
    }

    void prune_bytes() {
        while (bytes > bytes_cap && !output_lru.empty())
            evict_output_front();
        while (bytes > bytes_cap && !state_lru.empty())
            evict_state_front();
    }

    void touch_output(const Identity &prefix, Node &node) {
        if (node.output_listed) {
            output_lru.splice(output_lru.end(), output_lru, node.output_it);
            return;
        }
        output_lru.push_back(prefix);
        node.output_it = std::prev(output_lru.end());
        node.output_listed = true;
    }

    void touch_state(const Identity &prefix, Node &node, bool root) {
        if (root) {
            if (node.root_listed) {
                state_lru.splice(state_lru.end(), state_lru, node.root_it);
                return;
            }
            state_lru.push_back(StateToken{prefix, true});
            node.root_it = std::prev(state_lru.end());
            node.root_listed = true;
            return;
        }
        if (node.state_listed) {
            state_lru.splice(state_lru.end(), state_lru, node.state_it);
            return;
        }
        state_lru.push_back(StateToken{prefix, false});
        node.state_it = std::prev(state_lru.end());
        node.state_listed = true;
    }

    std::unordered_map<Identity, Node, IdentityHash>::iterator node_for(const Identity &prefix, FrameIndex frame) {
        auto found = nodes.find(prefix);
        if (found != nodes.end()) {
            found->second.frame = frame;
            return found;
        }
        auto inserted = nodes.emplace(prefix, Node{}).first;
        inserted->second.frame = frame;
        bytes += static_cast<long long>(sizeof(Node));
        return inserted;
    }

    void note_node_state(Node &node, const WorldState *state) {
        if (state == nullptr)
            return;
        node.state_identity = state->identity();
        node.steps = state->steps();
        node.preroll = state->settling();
        node.has_account = true;
    }

    void store_output(const Identity &prefix, FrameIndex frame, std::shared_ptr<const WorldFrameOutput> output,
                      const WorldState *state) {
        auto it = node_for(prefix, frame);
        Node &node = it->second;
        if (node.output != nullptr)
            bytes -= node.output->bytes();
        node.output = std::move(output);
        bytes += node.output->bytes();
        note_node_state(node, state);
        touch_output(prefix, node);
        prune_outputs();
        prune_bytes();
    }

    void store_state(const Identity &prefix, FrameIndex frame, std::shared_ptr<const WorldState> state, bool root) {
        if (state == nullptr)
            return;
        auto it = node_for(prefix, frame);
        Node &node = it->second;
        note_node_state(node, state.get());
        account_state(state);
        if (root) {
            unaccount_state(node.root_state);
            node.root_state = std::move(state);
            touch_state(prefix, node, true);
        } else {
            unaccount_state(node.checkpoint);
            node.checkpoint = std::move(state);
            touch_state(prefix, node, false);
        }
        prune_states();
        prune_bytes();
    }

    void store_cursor(const Identity &prefix, FrameIndex frame, std::shared_ptr<const WorldState> state) {
        if (state == nullptr)
            return;
        account_state(state);
        unaccount_state(cursor_state);
        cursor_state = std::move(state);
        cursor_prefix = prefix;
        cursor_frame = frame;
        prune_bytes();
    }

    void note_answered(FrameIndex frame, const Identity &prefix, const Node *node, const WorldState *local_state) {
        last_answered = true;
        last_frame = frame;
        last_prefix = prefix;
        last_state_identity_known = false;
        last_state_identity = Identity{};
        last_steps = 0;
        last_has_world = false;
        last_preroll = PhysicsSettlingReport{};
        if (node != nullptr && node->has_account) {
            last_state_identity_known = true;
            last_state_identity = node->state_identity;
            last_steps = node->steps;
            last_has_world = true;
            last_preroll = node->preroll;
        } else if (local_state != nullptr) {
            last_state_identity_known = true;
            last_state_identity = local_state->identity();
            last_steps = local_state->steps();
            last_has_world = true;
            last_preroll = local_state->settling();
        }
    }

    void prune_leaves(std::list<Leaf>::iterator keep) {
        while (leaves.size() > kMaxLeafEntries || (leaves_bytes > kMaxLeafBytes && leaves.size() > 1)) {
            auto front = leaves.begin();
            if (front == keep) {
                if (leaves.size() <= 1)
                    break;
                ++front;
            }
            const LeafKey key{front->configuration, front->edit_version, front->candidate};
            leaves_bytes -= front->tracked_bytes;
            leaf_index.erase(key);
            leaves.erase(front);
        }
    }

    std::list<Leaf>::iterator leaf_for(const Identity &configuration, const Identity &edit_version,
                                       const Identity &candidate, FrameIndex start) {
        const LeafKey key{configuration, edit_version, candidate};
        auto found = leaf_index.find(key);
        if (found != leaf_index.end()) {
            leaves.splice(leaves.end(), leaves, found->second);
            return found->second;
        }
        Leaf fresh;
        fresh.configuration = configuration;
        fresh.edit_version = edit_version;
        fresh.candidate = candidate;
        fresh.start = start;
        fresh.tracked_bytes = fresh.bytes();
        leaves.push_back(std::move(fresh));
        auto at = std::prev(leaves.end());
        leaves_bytes += at->tracked_bytes;
        leaf_index.emplace(key, at);
        prune_leaves(at);
        return at;
    }

    void prepare_pose(const EditData &edit, const session::View &view, FrameIndex frame) {
        DerivedStore &store = derived_store();
        store.the_pose_no_longer_stands();
        store.pose_at(edit, view, frame);
    }

    void ensure_stepper(const Identity &configuration, const PhysicsProfile &profile, const Vec3 &gravity,
                        FrameStep step) {
        if (stepper == nullptr || stepper_configuration != configuration) {
            stepper = make_bullet_physics_stepper(profile, gravity);
            stepper_configuration = configuration;
        }
        stepper->set_substeps(step.substeps);
    }
};

WorldHistorySlot::WorldHistorySlot() : impl(new Impl()) {}
WorldHistorySlot::~WorldHistorySlot() = default;

long long WorldHistorySlot::bytes() const { return impl == nullptr ? 0 : impl->bytes + impl->leaves_bytes; }

bool WorldHistorySlot::let_it_go() {
    if (impl == nullptr)
        return false;
    const bool held =
        !impl->nodes.empty() || !impl->leaves.empty() || impl->stepper != nullptr || impl->cursor_state != nullptr;
    if (!held)
        return false;
    impl->nodes.clear();
    impl->output_lru.clear();
    impl->state_lru.clear();
    impl->leaves.clear();
    impl->leaf_index.clear();
    impl->cursor_state.reset();
    impl->cursor_prefix = Identity{};
    impl->cursor_frame = -1;
    impl->state_uses.clear();
    impl->bytes = 0;
    impl->leaves_bytes = 0;
    impl->stepper.reset();
    impl->stepper_configuration = Identity{};
    impl->config_holds = false;
    return true;
}

Identity identity_of_world_configuration(const EditData &edit, const PhysicsPrerollSettings &preroll) {
    DerivedStore &store = derived_store();
    bind_assets(edit);
    WorldHistorySlot::Impl &impl = *store.history.impl;
    const std::vector<EvaluationModelSource> models = evaluation_model_sources_of(edit, store.assets);
    const std::vector<ModelConfigKey> model_keys = model_config_keys(models);
    const Identity project = edit.project().identity();
    const bool physics_enabled = edit.project().session().physics;
    const PhysicsProfile &profile = resolved_profile(edit);
    const FrameIndex seed_frame = edit.start_frame();
    const long long parses = store.assets.parses();
    if (impl.config_holds && impl.config_project == project && impl.config_physics == physics_enabled &&
        impl.config_seed == seed_frame && same_profile(impl.config_profile, profile) && impl.config_parses == parses &&
        same_preroll(impl.config_preroll, preroll) && impl.config_models == model_keys)
        return impl.config_identity;
    const FrameStep step = step_of_profile(profile, edit.project().session().substeps);
    impl.config_identity = values::physics_configuration_identity(
        profile, step.substeps, physics_enabled, edit.project().gravity(), seed_frame, preroll, models);
    impl.config_holds = true;
    impl.config_project = project;
    impl.config_physics = physics_enabled;
    impl.config_seed = seed_frame;
    impl.config_profile = profile;
    impl.config_parses = parses;
    impl.config_preroll = preroll;
    impl.config_models = model_keys;
    return impl.config_identity;
}

ExportWorldRead export_world_frame(const EditData &edit, const GestureOverride &candidate, FrameIndex frame) {
    DerivedStore &store = derived_store();
    WorldHistorySlot::Impl &impl = *store.history.impl;
    const std::chrono::steady_clock::time_point started = std::chrono::steady_clock::now();
    ExportWorldRead out;
    if (!edit.project().session().physics) {
        out.output = std::make_shared<WorldFrameOutput>();
        out.hit = true;
        impl.last_hit = true;
        impl.last_substeps = 0;
        impl.elapsed_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - started).count();
        return out;
    }
    bind_assets(edit);
    const session::View canonical = session::write_candidate(session::View{}, candidate);
    const Identity candidate_key = canonical.frame_key();
    const std::vector<EvaluationModelSource> models = evaluation_model_sources_of(edit, store.assets);
    const std::vector<PhysicsModelSource> physics = physics_model_sources_of(edit, store.assets);
    const PhysicsProfile &profile = resolved_profile(edit);
    const FrameStep step = step_of_profile(profile, edit.project().session().substeps);
    const PhysicsPrerollSettings preroll = preroll_in_effect(edit, canonical);
    const Identity configuration = identity_of_world_configuration(edit, preroll);
    const FrameIndex start = edit.start_frame();
    if (frame < start) {
        out.output = std::make_shared<WorldFrameOutput>();
        out.hit = true;
        impl.last_hit = true;
        impl.last_substeps = 0;
        impl.elapsed_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - started).count();
        return out;
    }
    std::list<WorldHistorySlot::Impl::Leaf>::iterator leaf_it =
        impl.leaf_for(configuration, edit.identity(), candidate_key, start);
    const std::size_t target_at = static_cast<std::size_t>(frame - start);
    FrameIndex prepared_frame = static_cast<FrameIndex>(-2);
    bool extended = false;
    if (leaf_it->prefixes.size() <= target_at) {
        const long long before = leaf_it->tracked_bytes;
        while (leaf_it->prefixes.size() <= target_at) {
            const FrameIndex at = static_cast<FrameIndex>(start + static_cast<FrameIndex>(leaf_it->prefixes.size()));
            impl.prepare_pose(edit, canonical, at);
            const bool include_master = at == start && seed_reads_master(preroll);
            const Identity input = values::physics_frame_input_identity(models, store.rig.poses, at, include_master);
            const Identity prefix = leaf_it->prefixes.empty()
                                        ? values::physics_prefix_extend(configuration, start, input)
                                        : values::physics_prefix_extend(leaf_it->prefixes.back(), at, input);
            leaf_it->prefixes.push_back(prefix);
            prepared_frame = at;
            extended = true;
        }
        leaf_it->tracked_bytes = leaf_it->bytes();
        impl.leaves_bytes += leaf_it->tracked_bytes - before;
        impl.prune_leaves(leaf_it);
    }
    const Identity target_prefix = leaf_it->prefixes[target_at];
    auto hit = impl.nodes.find(target_prefix);
    if (hit != impl.nodes.end() && hit->second.frame == frame && hit->second.output != nullptr) {
        WorldHistorySlot::Impl::Node &node = hit->second;
        impl.touch_output(target_prefix, node);
        if (node.checkpoint != nullptr)
            impl.touch_state(target_prefix, node, false);
        out.output = node.output;
        out.hit = true;
        out.walked_from = -1;
        impl.last_hit = true;
        impl.last_substeps = 0;
        impl.note_answered(frame, target_prefix, &node, node.checkpoint.get());
        impl.elapsed_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - started).count();
        return out;
    }
    impl.ensure_stepper(configuration, profile, edit.project().gravity(), step);
    std::shared_ptr<const WorldState> resume_state;
    FrameIndex first_to_step = start;
    FrameIndex resume_frame = start - 1;
    bool have_state = false;
    bool restarted_from_state = false;
    for (FrameIndex at = frame - 1; at >= start; --at) {
        const Identity prefix = leaf_it->prefixes[static_cast<std::size_t>(at - start)];
        auto found = impl.nodes.find(prefix);
        if (found != impl.nodes.end() && found->second.checkpoint != nullptr) {
            resume_state = found->second.checkpoint;
            first_to_step = static_cast<FrameIndex>(at + 1);
            resume_frame = at;
            have_state = true;
            impl.touch_state(prefix, found->second, false);
            restarted_from_state = true;
            break;
        }
        if (at == start)
            break;
    }
    if (!have_state) {
        const Identity start_prefix = leaf_it->prefixes[0];
        auto root = impl.nodes.find(start_prefix);
        if (root != impl.nodes.end() && root->second.root_state != nullptr) {
            resume_state = root->second.root_state;
            first_to_step = start;
            resume_frame = start;
            have_state = true;
            impl.touch_state(start_prefix, root->second, true);
            restarted_from_state = true;
        }
    }
    if (impl.cursor_state != nullptr && impl.cursor_frame >= start && impl.cursor_frame < frame &&
        (!have_state || impl.cursor_frame > resume_frame)) {
        const std::size_t cursor_at = static_cast<std::size_t>(impl.cursor_frame - start);
        if (cursor_at < leaf_it->prefixes.size() && leaf_it->prefixes[cursor_at] == impl.cursor_prefix) {
            resume_state = impl.cursor_state;
            first_to_step = static_cast<FrameIndex>(impl.cursor_frame + 1);
            have_state = true;
            restarted_from_state = true;
        }
    }
    FrameIndex skip_prepare_frame = static_cast<FrameIndex>(-2);
    if (!have_state) {
        if (prepared_frame != start)
            impl.prepare_pose(edit, canonical, start);
        impl.stepper->set_seed_preroll(preroll);
        impl.stepper->set_substeps(step.substeps);
        impl.stepper->build_world(physics, store.rig.poses, start);
        const std::shared_ptr<const WorldState> root_state = impl.stepper->world_state();
        const Identity start_prefix = leaf_it->prefixes[0];
        impl.store_state(start_prefix, start, root_state, true);
        resume_state = root_state;
        first_to_step = start;
        skip_prepare_frame = start;
        impl.builds += 1;
        impl.moves += 1;
    } else if (extended && prepared_frame == frame && first_to_step == frame) {
        skip_prepare_frame = frame;
    }
    out.walked_from = first_to_step;
    const WorldHistorySlot::Impl::Leaf &leaf_const = *leaf_it;
    FrameWalk walk;
    walk.first = first_to_step;
    walk.last = frame;
    walk.keep_from = first_to_step;
    walk.step = step;
    walk.pose_of_frame = [&](FrameIndex at) {
        if (at == skip_prepare_frame)
            return;
        impl.prepare_pose(edit, canonical, at);
    };
    std::shared_ptr<const WorldFrameOutput> target_output_local;
    std::shared_ptr<const WorldState> target_state_local;
    long long substeps_taken = 0;
    walk.frame_is_walked = [&](FrameIndex at, FrameStep) {
        const bool advanced = impl.stepper->last_frame_advanced();
        auto output = std::make_shared<WorldFrameOutput>();
        output->advanced = advanced;
        if (advanced)
            output->written_back = rows_after_write_back(store.rig.poses);
        const Identity prefix = leaf_const.prefixes[static_cast<std::size_t>(at - start)];
        const std::shared_ptr<const WorldState> state = impl.stepper->world_state();
        impl.store_output(prefix, at, output, state.get());
        const bool checkpoint =
            at > start &&
            (impl.state_interval > 0 && static_cast<long long>(at) % static_cast<long long>(impl.state_interval) == 0);
        if (checkpoint)
            impl.store_state(prefix, at, state, false);
        if (at == frame) {
            target_output_local = output;
            target_state_local = state;
        }
        substeps_taken += step.substeps;
    };
    if (resume_state != nullptr)
        impl.stepper->resume_world(resume_state);
    const FrameWalkResult walked = walk_frames(*impl.stepper, physics, store.rig.poses, walk);
    (void)walked;
    impl.moves += substeps_taken;
    if (restarted_from_state) {
        impl.snapshot_restores += 1;
        impl.replayed_frames += static_cast<long long>(frame - first_to_step) + 1;
    }
    impl.store_cursor(target_prefix, frame, target_state_local);
    auto answered = impl.nodes.find(target_prefix);
    WorldHistorySlot::Impl::Node *answer_node = nullptr;
    if (answered != impl.nodes.end()) {
        answer_node = &answered->second;
        if (answer_node->output != nullptr) {
            out.output = answer_node->output;
            impl.touch_output(target_prefix, *answer_node);
        }
    }
    if (out.output == nullptr)
        out.output = target_output_local != nullptr ? target_output_local : std::make_shared<WorldFrameOutput>();
    impl.note_answered(frame, target_prefix, answer_node, target_state_local.get());
    impl.last_hit = false;
    impl.last_substeps = substeps_taken;
    impl.elapsed_ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - started).count();
    return out;
}

ExportWorldSummary export_world_summary() {
    DerivedStore &store = derived_store();
    WorldHistorySlot::Impl &impl = *store.history.impl;
    ExportWorldSummary out;
    out.world_builds = impl.builds;
    out.snapshot_restores = impl.snapshot_restores;
    out.replayed_frames = impl.replayed_frames;
    out.hit = impl.last_hit;
    out.substeps = impl.last_substeps;
    out.moves = impl.moves;
    out.elapsed_ms = impl.elapsed_ms;
    out.steps = impl.last_steps;
    out.has_world = impl.last_has_world;
    out.preroll = impl.last_preroll;
    return out;
}

ExportWorldIdentity export_world_identity() {
    DerivedStore &store = derived_store();
    const WorldHistorySlot::Impl &impl = *store.history.impl;
    ExportWorldIdentity out;
    out.answered = impl.last_answered;
    if (!impl.last_answered)
        return out;
    out.frame = impl.last_frame;
    out.prefix = impl.last_prefix;
    if (impl.last_state_identity_known) {
        out.state = impl.last_state_identity;
        out.has_state = true;
    }
    return out;
}

std::string the_export_rule_refusal(OperatorId op, const session::View &view) {
    if (view.preview() == session::kPreviewExport)
        return {};
    return TextBuilder()
        .literal(name_of(op))
        .literal(": refusing: this reading requires the export preview, but the current preview is '")
        .literal(view.preview())
        .literal("'. Use ")
        .literal(name_of(OperatorId::set_preview))
        .literal("('")
        .literal(session::kPreviewExport)
        .literal("') first; nothing was done")
        .take();
}

SettledFramePose the_settled_pose_of_a_frame(const EditData &edit, const session::View &view, long long asked) {
    SettledFramePose out;
    const FrameIndex first = edit.start_frame();
    const FrameIndex last = max_key_frame(edit);
    if (asked < static_cast<long long>(first) || asked > static_cast<long long>(last)) {
        out.refusal = TextBuilder()
                          .literal("the frame this call names (")
                          .integer(asked)
                          .literal(") is outside the range the poses of this value cover (")
                          .integer(static_cast<long long>(first))
                          .literal(" to ")
                          .integer(static_cast<long long>(last))
                          .literal(")")
                          .take();
        return out;
    }
    const FrameIndex frame = static_cast<FrameIndex>(asked);
    DerivedStore &store = derived_store();
    const session::View rule =
        session::write_candidate(session::write_preview(view, session::kPreviewExport), GestureOverride{});
    if (!edit.project().session().physics) {
        store.the_pose_no_longer_stands();
        out.poses = &store.pose_at(edit, rule, frame);
        return out;
    }
    const ExportWorldRead read = export_world_frame(edit, GestureOverride{}, frame);
    out.output = read.output;
    const bool settled_already =
        store.pose_stands_at(edit.identity(), rule.frame_key(), frame) && store.rig.write_back_folded;
    if (!settled_already) {
        store.the_pose_no_longer_stands();
        store.pose_at(edit, rule, frame);
        if (out.output != nullptr && !out.output->written_back.empty()) {
            write_back_folded_into_the_pose(edit, rule, frame, out.output->written_back);
        } else {
            store.rig.write_back_folded = true;
        }
    }
    out.poses = &store.pose_at(edit, rule, frame);
    return out;
}

}
}
