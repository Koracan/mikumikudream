import mmdm.types;
#include "gui/projection_readings.h"

namespace mmdm {
namespace gui {

void StateReadingSink::key(std::string_view name) { key_ = name; }

void StateReadingSink::text(std::string_view value) {
    if (in_model_ && key_ == "name")
        reading_.model_name.assign(value);
    key_.clear();
}

void StateReadingSink::integer(long long value) {
    if (in_model_ && key_ == "bones")
        reading_.bones = value;
    key_.clear();
}

void StateReadingSink::truth(bool value) {
    if (key_ == "dirty")
        reading_.dirty = value;
    key_.clear();
}

void StateReadingSink::null() {
    if (key_ == "model")
        reading_.has_model = false;
    key_.clear();
}

void StateReadingSink::begin_object() {
    if (key_ == "model") {
        in_model_ = true;
        reading_.has_model = true;
    }
    key_.clear();
}

void StateReadingSink::end_object() {
    in_model_ = false;
    key_.clear();
}

void StateReadingSink::begin_array() { key_.clear(); }

void PropertiesReadingSink::key(std::string_view name) { key_ = name; }

void PropertiesReadingSink::push_child_object() {
    const Frame parent = top();
    Frame child = Frame::Other;
    if (parent == Frame::Root) {
        if (key_ == "pose")
            child = Frame::Pose;
        else if (key_ == "morph")
            child = Frame::Morph;
        else if (key_ == "camera")
            child = Frame::Camera;
        else if (key_ == "ik")
            child = Frame::Ik;
        else if (key_ == "external_parent")
            child = Frame::ExternalParent;
    } else if (parent == Frame::ExternalModels) {
        reading_.external_parent.models.emplace_back();
        child = Frame::ExternalModel;
    }
    frames_.push_back(child);
    key_.clear();
}

void PropertiesReadingSink::push_child_array() {
    const Frame parent = top();
    Frame child = Frame::Other;
    switch (parent) {
    case Frame::Pose:
        if (key_ == "translation")
            child = Frame::PoseTranslation;
        else if (key_ == "rotation")
            child = Frame::PoseRotation;
        break;
    case Frame::Camera:
        if (key_ == "look_at")
            child = Frame::CameraLookAt;
        else if (key_ == "rotation")
            child = Frame::CameraRotation;
        break;
    case Frame::Ik:
        if (key_ == "switch_keys")
            child = Frame::IkSwitchKeys;
        break;
    case Frame::ExternalParent:
        if (key_ == "bindings")
            child = Frame::ExternalBindings;
        else if (key_ == "models")
            child = Frame::ExternalModels;
        break;
    case Frame::ExternalModel:
        if (key_ == "ring")
            child = Frame::ExternalRing;
        break;
    default:
        break;
    }
    frames_.push_back(child);
    key_.clear();
}

void PropertiesReadingSink::begin_object() { push_child_object(); }

void PropertiesReadingSink::end_object() {
    if (!frames_.empty())
        frames_.pop_back();
    key_.clear();
}

void PropertiesReadingSink::begin_array() { push_child_array(); }

void PropertiesReadingSink::end_array() {
    if (!frames_.empty())
        frames_.pop_back();
    key_.clear();
}

void PropertiesReadingSink::text(std::string_view value) {
    switch (top()) {
    case Frame::Pose:
        if (key_ == "bone_name")
            reading_.pose.bone_name.assign(value);
        else if (key_ == "problem")
            reading_.pose.problem.assign(value);
        break;
    case Frame::Morph:
        if (key_ == "morph")
            reading_.morph.morph.assign(value);
        else if (key_ == "problem")
            reading_.morph.problem.assign(value);
        break;
    case Frame::Camera:
        if (key_ == "source")
            reading_.camera.source.assign(value);
        break;
    case Frame::Ik:
        if (key_ == "chain")
            reading_.ik.chain.assign(value);
        else if (key_ == "switch_bone")
            reading_.ik.switch_bone.assign(value);
        else if (key_ == "problem")
            reading_.ik.problem.assign(value);
        break;
    case Frame::ExternalParent: {
        auto &out = reading_.external_parent;
        if (key_ == "model")
            out.model.assign(value);
        else if (key_ == "node")
            out.node.assign(value);
        else if (key_ == "target_model")
            out.target_model.assign(value);
        else if (key_ == "target_bone")
            out.target_bone.assign(value);
        else if (key_ == "problem")
            out.problem.assign(value);
        break;
    }
    case Frame::ExternalModel:
        if (!reading_.external_parent.models.empty()) {
            auto &model = reading_.external_parent.models.back();
            if (key_ == "model")
                model.model.assign(value);
            else if (key_ == "label")
                model.label.assign(value);
        }
        break;
    case Frame::ExternalRing:
        if (!reading_.external_parent.models.empty())
            reading_.external_parent.models.back().ring.emplace_back(value);
        break;
    default:
        break;
    }
    key_.clear();
}

void PropertiesReadingSink::integer(long long value) {
    switch (top()) {
    case Frame::Root:
        if (key_ == "frame")
            reading_.frame = value;
        break;
    case Frame::Pose:
        if (key_ == "bone")
            reading_.pose.bone = value;
        break;
    case Frame::Morph:
        if (key_ == "index")
            reading_.morph.index = value;
        break;
    case Frame::IkSwitchKeys:
        reading_.ik.switch_keys.push_back(static_cast<FrameIndex>(value));
        break;
    case Frame::ExternalBindings:
        reading_.external_parent.bindings.push_back(static_cast<FrameIndex>(value));
        break;
    default:
        break;
    }
    key_.clear();
}

void PropertiesReadingSink::number(double value) {
    switch (top()) {
    case Frame::PoseTranslation:
        reading_.pose.translation.push_back(value);
        break;
    case Frame::PoseRotation:
        reading_.pose.rotation.push_back(value);
        break;
    case Frame::CameraLookAt:
        reading_.camera.look_at.push_back(value);
        break;
    case Frame::CameraRotation:
        reading_.camera.rotation.push_back(value);
        break;
    case Frame::Morph:
        if (key_ == "weight")
            reading_.morph.weight = value;
        break;
    case Frame::Camera:
        if (key_ == "distance")
            reading_.camera.distance = value;
        else if (key_ == "fov_degrees")
            reading_.camera.fov_degrees = value;
        break;
    case Frame::IkSwitchKeys:
        reading_.ik.switch_keys.push_back(static_cast<FrameIndex>(value));
        break;
    case Frame::ExternalBindings:
        reading_.external_parent.bindings.push_back(static_cast<FrameIndex>(value));
        break;
    default:
        break;
    }
    key_.clear();
}

void PropertiesReadingSink::truth(bool value) {
    switch (top()) {
    case Frame::Pose:
        if (key_ == "ok")
            reading_.pose.ok = value;
        else if (key_ == "can_translate")
            reading_.pose.can_translate = value;
        else if (key_ == "can_rotate")
            reading_.pose.can_rotate = value;
        break;
    case Frame::Morph:
        if (key_ == "ok")
            reading_.morph.ok = value;
        else if (key_ == "selected")
            reading_.morph.selected = value;
        break;
    case Frame::Camera:
        if (key_ == "selected")
            reading_.camera.selected = value;
        else if (key_ == "perspective")
            reading_.camera.perspective = value;
        break;
    case Frame::Ik:
        if (key_ == "selected")
            reading_.ik.selected = value;
        else if (key_ == "driven")
            reading_.ik.driven = value;
        break;
    case Frame::ExternalParent: {
        auto &out = reading_.external_parent;
        if (key_ == "selected")
            out.selected = value;
        else if (key_ == "bound")
            out.bound = value;
        else if (key_ == "alive")
            out.alive = value;
        else if (key_ == "has_record")
            out.has_record = value;
        break;
    }
    default:
        break;
    }
    key_.clear();
}

void PropertiesReadingSink::null() { key_.clear(); }

}
}
