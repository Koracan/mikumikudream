#pragma once

#include "core/key_types.h"
#include "io/data_sink.h"

#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace gui {

struct StateReading {
    bool dirty = false;
    bool has_model = false;
    std::string model_name;
    long long bones = 0;
    bool operator==(const StateReading &) const = default;
};

struct PropertiesReading {
    struct Pose {
        bool ok = false;
        long long bone = 0;
        std::string bone_name;
        std::vector<double> translation;
        std::vector<double> rotation;
        bool can_translate = false;
        bool can_rotate = false;
        std::string problem;
        bool operator==(const Pose &) const = default;
    };
    struct Morph {
        bool ok = false;
        bool selected = false;
        long long index = 0;
        std::string morph;
        double weight = 0.0;
        std::string problem;
        bool operator==(const Morph &) const = default;
    };
    struct Camera {
        bool selected = false;
        std::string source;
        std::vector<double> look_at;
        std::vector<double> rotation;
        double distance = 0.0;
        double fov_degrees = 0.0;
        bool perspective = false;
        bool operator==(const Camera &) const = default;
    };
    struct Ik {
        bool selected = false;
        std::string chain;
        std::string switch_bone;
        bool driven = false;
        std::vector<FrameIndex> switch_keys;
        std::string problem;
        bool operator==(const Ik &) const = default;
    };
    struct ExternalParent {
        struct Model {
            std::string model;
            std::string label;
            std::vector<std::string> ring;
            bool operator==(const Model &) const = default;
        };
        bool selected = false;
        std::string model;
        std::string node;
        bool bound = false;
        std::string target_model;
        std::string target_bone;
        bool alive = false;
        bool has_record = false;
        std::vector<FrameIndex> bindings;
        std::vector<Model> models;
        std::string problem;
        bool operator==(const ExternalParent &) const = default;
    };
    long long frame = -1;
    Pose pose;
    Morph morph;
    Camera camera;
    Ik ik;
    ExternalParent external_parent;
    bool operator==(const PropertiesReading &) const = default;
};

class StateReadingSink : public io::NullSink {
  public:
    const StateReading &take() const { return reading_; }

    void key(std::string_view name) override;
    void text(std::string_view value) override;
    void integer(long long value) override;
    void truth(bool value) override;
    void null() override;
    void begin_object() override;
    void end_object() override;
    void begin_array() override;

  private:
    StateReading reading_;
    std::string key_;
    bool in_model_ = false;
};

class PropertiesReadingSink : public io::NullSink {
  public:
    const PropertiesReading &take() const { return reading_; }

    void key(std::string_view name) override;
    void text(std::string_view value) override;
    void integer(long long value) override;
    void number(double value) override;
    void truth(bool value) override;
    void null() override;
    void begin_object() override;
    void end_object() override;
    void begin_array() override;
    void end_array() override;

  private:
    enum class Frame {
        Root,
        Pose,
        Morph,
        Camera,
        Ik,
        ExternalParent,
        ExternalModel,
        PoseTranslation,
        PoseRotation,
        CameraLookAt,
        CameraRotation,
        IkSwitchKeys,
        ExternalBindings,
        ExternalModels,
        ExternalRing,
        Other
    };

    Frame top() const { return frames_.empty() ? Frame::Root : frames_.back(); }
    void push_child_object();
    void push_child_array();

    PropertiesReading reading_;
    std::string key_;
    std::vector<Frame> frames_;
};

}
}
