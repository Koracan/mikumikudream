module;

#include "mmdm_version.h"

#include <map>
#include <string>
#include <vector>

export module mmdm.manifest;

import mmdm.physics;

export namespace mmdm {

inline constexpr const char *kManifestFileName = "manifest.json";
inline constexpr const char *kToolName = MMDM_TOOL_NAME;

struct ManifestEntry {
    std::string role;
    std::string path;
    std::string sha256;
    long long bytes = 0;
};

struct ManifestOperator {
    std::string name;
    std::map<std::string, std::string> params;
};

struct ManifestTool {
    std::string name = kToolName;
    std::string version;
    std::string build_kind;
};

struct ManifestBullet {
    std::string version = "2.76";
    int bt_bullet_version = 276;
};

struct ManifestConventions {
    std::string coordinate_system = "mmd";
    std::string handedness = "left";
    std::string up_axis = "y";
    std::string unit = "mmd_unit_8cm";
    double fps = 30.0;
};

struct ManifestTimeline {
    double fps = 30.0;
    long long start = 0;
    long long end = 0;
    long long frames = 0;
};

struct ManifestPhysics {
    std::string profile_name;
    std::string profile_sha256;
    int substeps = 1;
    double gravity[3] = {0.0, -98.0, 0.0};
    bool has_start_frame = false;
    long long start_frame = 0;
};

struct ManifestPhysicsInputs {
    bool recorded = false;
    std::string profile_name;
    std::string profile_sha256;
    std::string profile_origin;
    std::string profile_source;
    int substeps = 1;
    std::string substeps_source;
    double gravity[3] = {0.0, -98.0, 0.0};
    std::string gravity_source;
    long long start_frame = 0;
    std::string start_frame_source;
    std::string preroll_seed;
    int preroll_blend_steps = 0;
    int preroll_hold_steps = 0;
    int preroll_curve_x1 = 0;
    int preroll_curve_y1 = 0;
    int preroll_curve_x2 = 0;
    int preroll_curve_y2 = 0;
    std::string preroll_source;
};

//   One model of the world a product was baked in, named the way that world's own key names it: the number the edit data
//   carries and the identity of the asset it stands for - the name and the three tables its bones, bodies and joints
//   come from. The file behind it is what inputs records; this section says who the world was made of.
struct ManifestWorldModel {
    long long model = 0;
    std::string name;
    //   The bone that carries this model's whole stance, empty for a model without bones.
    std::string master_bone;
    long long bones = 0;
    long long rigid_bodies = 0;
    long long joints = 0;
};

struct ManifestWorld {
    bool recorded = false;
    std::vector<ManifestWorldModel> models;
};

struct ManifestSettling {
    bool recorded = false;
    int blend_steps = 0;
    int hold_steps = 0;
    long long steps = 0;
    int dynamic_bodies = 0;
    double max_linear_velocity = 0.0;
    double max_angular_velocity = 0.0;
    double max_step_displacement = 0.0;
};

struct ManifestJointBoxFamily {
    int judged = 0;
    int violating = 0;
    double worst_excess = 0.0;
    std::string worst_joint;
    int worst_axis = -1;
};

struct ManifestJointBoxSnapshot {
    long long frame = 0;
    ManifestJointBoxFamily translation;
    ManifestJointBoxFamily angular;
};

//   One binding a product's keys were folded from: the number of the model the node hung on and the name of the bone of
//   it. The product carries the edge in its own keys and no longer depends on it, so this is the only place a reader of
//   the product can learn who it was folded from.
struct ManifestFoldedTarget {
    long long model = 0;
    std::string bone;
};

struct ManifestFolds {
    bool recorded = false;
    std::vector<ManifestFoldedTarget> targets;
};

struct ManifestStartPoseFeasibility {
    bool recorded = false;
    ManifestJointBoxSnapshot preroll_end;
    ManifestJointBoxSnapshot start_frame;
};

struct Manifest {
    ManifestTool tool;
    ManifestBullet bullet;
    ManifestConventions conventions;
    ManifestTimeline timeline;
    ManifestPhysics physics;
    ManifestPhysicsInputs physics_inputs;
    ManifestWorld world;
    ManifestSettling settling;
    ManifestStartPoseFeasibility feasibility;
    ManifestFolds folds;
    std::vector<ManifestEntry> inputs;
    std::vector<ManifestEntry> outputs;
    std::vector<ManifestOperator> operators;
    std::string generated_at_utc;
};

// 路径统一成正斜杠（Windows 的 \ 换成 /）：跨机器比较时路径不变。

std::string forward_slashes(const std::string &path);

std::string sha256_file(const std::string &path, std::string *err);

std::string profile_source_sha256(const PhysicsProfile &profile, std::string *err);

bool file_bytes(const std::string &path, long long *out_bytes, std::string *err);

bool is_sha256_hex(const std::string &value);

bool make_entry(const std::string &role, const std::string &path, ManifestEntry *out, std::string *err);

std::string manifest_json(const Manifest &manifest, bool stamp);

bool write_manifest(const std::string &path, const Manifest &manifest, bool stamp, std::string *err);

std::vector<std::string> manifest_path_candidates(const std::string &manifest_path, const std::string &entry_path);

}
