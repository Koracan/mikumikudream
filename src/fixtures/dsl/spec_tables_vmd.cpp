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

const FieldRow kVmdFields[] = {
    {"version", FieldKind::kInt32, slot_of<&io::VmdFile::version>, 1, nullptr},
    {"model_name", FieldKind::kName, slot_of<&io::VmdFile::model_name>, 1, nullptr},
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
    return &spec.vmd;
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

}

const RecordRow kVmdRecords[] = {
    {"vmd", {kVmdFields, sizeof(kVmdFields) / sizeof(kVmdFields[0])}, open_vmd, close_nothing, false},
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

}
}
}
