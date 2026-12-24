import mmdm.vmd;
#include "fixtures/dsl/spec_sections.h"

namespace mmdm {
namespace fixtures {
namespace dsl {
namespace {

// 曲线组的落点：组是数组的一格，而 &T::member[index] 不是合法的成员指针表达式，所以退一层函数指针。
template <int Channel> void *bone_curve_slot(void *base) {
    return static_cast<void *>(&static_cast<io::VmdBoneKey *>(base)->curve[Channel]);
}

template <int Channel> void *camera_curve_slot(void *base) {
    return static_cast<void *>(&static_cast<io::VmdCameraKey *>(base)->curve[Channel]);
}

// vmd 那一行的 base 是 SpecFile 自己：这一行既写 io::VmdFile 的两格，也写这份规格对动作的两条声明。
// 所以 POD 那两格退一层函数指针，不给字段表加第二条 base。
void *vmd_version_slot(void *base) { return &static_cast<SpecFile *>(base)->vmd.version; }
void *vmd_model_name_slot(void *base) { return &static_cast<SpecFile *>(base)->vmd.model_name; }

// 两条声明的词表：动作类别的那两个词与 manifest 的 vmd_kind 同源，段名与 io 的段同名。
const Choice kMotionKinds[] = {
    {"model_motion", 0},
    {"camera_motion", 1},
    {nullptr, 0},
};

// 表里的次序就是文件里的次序（骨、形态、相机、光照、IK）：通道纪律靠它说「哪一段在前面」。
// 相机与光照是可选段：空着也不妨碍别的段被读到，但非空时会挡住排在它们后面的段；骨、形态、IK 是模型动作的
// 内容，三种都非空就不会是相机动作。
const Choice kMotionSegments[] = {
    {"bone", 0}, {"morph", 1}, {"camera", 2}, {"light", 3}, {"ik", 4}, {nullptr, 0},
};

const FieldRow kVmdFields[] = {
    {"version", FieldKind::kInt32, vmd_version_slot, 1, nullptr},
    {"model_name", FieldKind::kName, vmd_model_name_slot, 1, nullptr},
    {"kind", FieldKind::kWord, slot_of<&SpecFile::motion_kind>, 1, kMotionKinds},
    {"measures", FieldKind::kWord, slot_of<&SpecFile::motion_measures>, 1, kMotionSegments},
};

const FieldRow kBoneKeyFields[] = {
    {"bone_name", FieldKind::kName, slot_of<&io::VmdBoneKey::bone_name>, 1, nullptr},
    {"frame", FieldKind::kUInt32, slot_of<&io::VmdBoneKey::frame>, 1, nullptr},
    {"position", FieldKind::kFloat, slot_of<&io::VmdBoneKey::position>, 3, nullptr},
    {"rotation", FieldKind::kFloat, slot_of<&io::VmdBoneKey::rotation>, 4, nullptr},
    {"curve_x", FieldKind::kBezier, bone_curve_slot<io::kVmdChannelX>, 1, nullptr},
    {"curve_y", FieldKind::kBezier, bone_curve_slot<io::kVmdChannelY>, 1, nullptr},
    {"curve_z", FieldKind::kBezier, bone_curve_slot<io::kVmdChannelZ>, 1, nullptr},
    {"curve_rotation", FieldKind::kBezier, bone_curve_slot<io::kVmdChannelRotation>, 1, nullptr},
};

const FieldRow kMorphKeyFields[] = {
    {"morph_name", FieldKind::kName, slot_of<&io::VmdMorphKey::morph_name>, 1, nullptr},
    {"frame", FieldKind::kUInt32, slot_of<&io::VmdMorphKey::frame>, 1, nullptr},
    {"weight", FieldKind::kFloat, slot_of<&io::VmdMorphKey::weight>, 1, nullptr},
};

const FieldRow kCameraKeyFields[] = {
    {"frame", FieldKind::kUInt32, slot_of<&io::VmdCameraKey::frame>, 1, nullptr},
    {"distance", FieldKind::kFloat, slot_of<&io::VmdCameraKey::distance>, 1, nullptr},
    {"position", FieldKind::kFloat, slot_of<&io::VmdCameraKey::position>, 3, nullptr},
    {"rotation", FieldKind::kFloat, slot_of<&io::VmdCameraKey::rotation>, 3, nullptr},
    {"fov", FieldKind::kInt32, slot_of<&io::VmdCameraKey::fov_degrees>, 1, nullptr},
    {"projection", FieldKind::kUInt8, slot_of<&io::VmdCameraKey::projection>, 1, nullptr},
    {"curve_x", FieldKind::kBezier, camera_curve_slot<io::kVmdCameraX>, 1, nullptr},
    {"curve_y", FieldKind::kBezier, camera_curve_slot<io::kVmdCameraY>, 1, nullptr},
    {"curve_z", FieldKind::kBezier, camera_curve_slot<io::kVmdCameraZ>, 1, nullptr},
    {"curve_rotation", FieldKind::kBezier, camera_curve_slot<io::kVmdCameraRotation>, 1, nullptr},
    {"curve_distance", FieldKind::kBezier, camera_curve_slot<io::kVmdCameraDistance>, 1, nullptr},
    {"curve_fov", FieldKind::kBezier, camera_curve_slot<io::kVmdCameraFov>, 1, nullptr},
};

const FieldRow kLightKeyFields[] = {
    {"frame", FieldKind::kUInt32, slot_of<&io::VmdLightKey::frame>, 1, nullptr},
    {"color", FieldKind::kFloat, slot_of<&io::VmdLightKey::color>, 3, nullptr},
    {"position", FieldKind::kFloat, slot_of<&io::VmdLightKey::position>, 3, nullptr},
};

const FieldRow kIkKeyFields[] = {
    {"frame", FieldKind::kUInt32, slot_of<&io::VmdIkKey::frame>, 1, nullptr},
    {"visible", FieldKind::kBool, slot_of<&io::VmdIkKey::visible>, 1, nullptr},
};

const FieldRow kIkEnableFields[] = {
    {"bone", FieldKind::kName, slot_of<&io::VmdIkEnable::bone_name>, 1, nullptr},
    {"enabled", FieldKind::kBool, slot_of<&io::VmdIkEnable::enabled>, 1, nullptr},
};

void *open_vmd(SpecFile &spec, RecordElement &) {
    spec.has_vmd = true;
    return &spec;
}

void *open_bone_key(SpecFile &, RecordElement &element) { return &element.bone_key; }
void *open_morph_key(SpecFile &, RecordElement &element) { return &element.morph_key; }
void *open_camera_key(SpecFile &, RecordElement &element) { return &element.camera_key; }
void *open_light_key(SpecFile &, RecordElement &element) { return &element.light_key; }
void *open_ik_key(SpecFile &, RecordElement &element) { return &element.ik_key; }
void *open_ik_enable(SpecFile &, RecordElement &element) { return &element.ik_enable; }

bool close_nothing(SpecFile &, const RecordLine &, RecordElement &, std::string *) { return true; }

bool close_bone_key(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *) {
    spec.vmd.bone_keys.push_back(element.bone_key);
    return true;
}

bool close_morph_key(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *) {
    spec.vmd.morph_keys.push_back(element.morph_key);
    return true;
}

bool close_camera_key(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *) {
    spec.vmd.camera_keys.push_back(element.camera_key);
    return true;
}

bool close_light_key(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *) {
    spec.vmd.light_keys.push_back(element.light_key);
    return true;
}

bool close_ik_key(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *) {
    spec.vmd.ik_keys.push_back(element.ik_key);
    return true;
}

// ik 开关的那一串属于它上面最近的那一条 ik 键。
bool close_ik_enable(SpecFile &spec, const RecordLine &, RecordElement &element, std::string *why) {
    if (spec.vmd.ik_keys.empty()) {
        *why = "there is no ik_key above this line for the enable entry to belong to";
        return false;
    }
    spec.vmd.ik_keys.back().ik_enables.push_back(element.ik_enable);
    return true;
}

// 内容里有没有那一段：段名一一对应 POD 里的那个向量，没有第二张「段 → 向量」的表可查。
bool motion_carries(const io::VmdFile &vmd, const std::string &segment) {
    if (segment == "bone")
        return !vmd.bone_keys.empty();
    if (segment == "morph")
        return !vmd.morph_keys.empty();
    if (segment == "camera")
        return !vmd.camera_keys.empty();
    if (segment == "light")
        return !vmd.light_keys.empty();
    if (segment == "ik")
        return !vmd.ik_keys.empty();
    return false;
}

bool optional_segment(const std::string &segment) { return segment == "camera" || segment == "light"; }

// 这份动作带着哪几段，按文件里的次序（也就是 kMotionSegments 的次序）。
std::vector<std::string> motion_tracks(const io::VmdFile &vmd) {
    std::vector<std::string> out;
    for (const Choice *row = kMotionSegments; row->word != nullptr; ++row) {
        if (motion_carries(vmd, row->word))
            out.push_back(row->word);
    }
    return out;
}

std::string joined_segments(const std::vector<std::string> &segments) {
    std::string out;
    for (const std::string &segment : segments)
        out += (out.empty() ? "" : ", ") + segment;
    return out;
}

std::string tracks_summary(const std::vector<std::string> &tracks) {
    if (tracks.empty())
        return "no segment at all";
    return "only the " + joined_segments(tracks) + (tracks.size() == 1 ? " segment" : " segments");
}

}

const RecordRow kVmdRecords[] = {
    // 这条记录写全四格：一份规格必须说出自己是哪一类动作（kind）、要测哪一段（measures），没有默认值兜底。
    {"vmd", {kVmdFields, sizeof(kVmdFields) / sizeof(kVmdFields[0])}, open_vmd, close_nothing, true, true},
    {"bone_key",
     {kBoneKeyFields, sizeof(kBoneKeyFields) / sizeof(kBoneKeyFields[0])},
     open_bone_key,
     close_bone_key,
     false},
    {"morph_key",
     {kMorphKeyFields, sizeof(kMorphKeyFields) / sizeof(kMorphKeyFields[0])},
     open_morph_key,
     close_morph_key,
     false},
    {"camera_key",
     {kCameraKeyFields, sizeof(kCameraKeyFields) / sizeof(kCameraKeyFields[0])},
     open_camera_key,
     close_camera_key,
     true},
    {"light_key",
     {kLightKeyFields, sizeof(kLightKeyFields) / sizeof(kLightKeyFields[0])},
     open_light_key,
     close_light_key,
     false},
    {"ik_key", {kIkKeyFields, sizeof(kIkKeyFields) / sizeof(kIkKeyFields[0])}, open_ik_key, close_ik_key, false},
    {"ik_enable",
     {kIkEnableFields, sizeof(kIkEnableFields) / sizeof(kIkEnableFields[0])},
     open_ik_enable,
     close_ik_enable,
     false},
};

const std::size_t kVmdRecordCount = sizeof(kVmdRecords) / sizeof(kVmdRecords[0]);

// 词表只给出那两个词（model_motion / camera_motion），所以这里只分两支：不是相机动作就是模型动作。
std::string channel_discipline_problem(const SpecFile &spec) {
    const std::vector<std::string> tracks = motion_tracks(spec.vmd);
    if (spec.motion_kind == "camera_motion") {
        std::vector<std::string> model_channels;
        for (const char *segment : {"bone", "morph", "ik"}) {
            if (motion_carries(spec.vmd, segment))
                model_channels.push_back(segment);
        }
        if (!model_channels.empty())
            return std::string("declares itself a camera motion (kind=camera_motion) yet carries the model channel") +
                   (model_channels.size() == 1 ? " " : "s ") + joined_segments(model_channels) +
                   " -- a camera motion and a model motion are two different files in MMD: bone, morph and ik keys "
                   "are the content of a model motion";
        if (!motion_carries(spec.vmd, "camera"))
            return "declares itself a camera motion (kind=camera_motion), but not one camera key is in this motion "
                   "(the declaration does not match the content)";
    } else {
        if (motion_carries(spec.vmd, "camera"))
            return "declares itself a model motion (kind=model_motion) yet carries the camera segment -- a camera "
                   "motion and a model motion are two different files in MMD, and a non-empty camera segment makes "
                   "MMD stop reading every segment behind it, so a segment that was not read would pass for a "
                   "segment with different semantics";
        if (!motion_carries(spec.vmd, "bone") && !motion_carries(spec.vmd, "morph"))
            return "declares itself a model motion (kind=model_motion), but both the bone keys and the morph keys "
                   "are empty (the declaration does not match the content)";
    }
    if (!motion_carries(spec.vmd, spec.motion_measures))
        return "declares it measures the " + spec.motion_measures + " segment, but this motion carries " +
               tracks_summary(tracks) + " (the declaration does not match the content)";
    std::string blocking;
    for (const Choice *row = kMotionSegments; row->word != nullptr && spec.motion_measures != row->word; ++row) {
        if (!optional_segment(row->word) || !motion_carries(spec.vmd, row->word))
            continue;
        blocking += (blocking.empty() ? "" : " / ") + std::string(row->word);
    }
    if (!blocking.empty())
        return "declares it measures the " + spec.motion_measures + " segment, but a non-empty " + blocking +
               " segment is in front of it -- a non-empty camera segment makes real MMD stop reading every segment "
               "behind it, so \"the " +
               spec.motion_measures + " segment was not read\" would pass for \"different semantics\"";
    return {};
}

}
}
}
