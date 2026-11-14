#include "operators/write_gates.h"

#include <utility>

namespace mmdm {
namespace operators {

namespace {

//   One gate call, with the delta kept: the gate writes into the cell this struct holds, so a caller has the value and the
//   account of it in one hand and cannot pass one on without the other.
template <class Gate> WrittenEdit the_write(Gate &&gate) {
    WrittenEdit written;
    written.value = gate(written);
    return written;
}

}

WrittenEdit a_bone_key_written(const EditData &old, const BoneKeyWrite &write) {
    return the_write([&old, &write](WrittenEdit &written) {
        return write_a_bone_key(old, write, &written.delta, nullptr, &written.problem);
    });
}

WrittenEdit a_morph_key_written(const EditData &old, const MorphKeyWrite &write) {
    return the_write([&old, &write](WrittenEdit &written) {
        return write_a_morph_key(old, write, &written.delta, nullptr, &written.problem);
    });
}

WrittenEdit a_controller_key_written(const EditData &old, const ControllerKeyWrite &write) {
    return the_write([&old, &write](WrittenEdit &written) {
        return write_a_controller_key(old, write, &written.delta, nullptr, &written.problem);
    });
}

WrittenEdit a_controller_track_dropped(const EditData &old, const ControllerTrackDrop &write) {
    return the_write([&old, &write](WrittenEdit &written) {
        return drop_the_controller_track_named(old, write, &written.delta, &written.problem);
    });
}

WrittenEdit an_ik_switch_written(const EditData &old, const IkSwitchWrite &write) {
    return the_write([&old, &write](WrittenEdit &written) {
        return write_an_ik_switch(old, write, &written.delta, nullptr, &written.problem);
    });
}

WrittenEdit a_motion_written(const EditData &old, const MotionWrite &write) {
    return the_write([&old, &write](WrittenEdit &written) {
        return write_the_motion(old, write, &written.delta, &written.problem);
    });
}

WrittenEdit a_graph_written(const EditData &old, const GraphWrite &write) {
    return the_write(
        [&old, &write](WrittenEdit &written) { return write_the_graph(old, write, &written.delta, &written.problem); });
}

WrittenEdit a_camera_key_written(const EditData &old, const CameraKeyWrite &write) {
    return the_write([&old, &write](WrittenEdit &written) {
        return write_a_camera_key(old, write, &written.delta, nullptr, &written.problem);
    });
}

WrittenEdit a_camera_track_written(const EditData &old, const CameraTrackWrite &write) {
    return the_write(
        [&old, &write](WrittenEdit &written) { return write_the_camera_track(old, write, &written.delta); });
}

WrittenEdit a_project_written(const EditData &old, const ProjectValue &project) {
    return the_write(
        [&old, &project](WrittenEdit &written) { return write_the_project(old, project, &written.delta); });
}

WrittenEdit a_model_added(const EditData &old, const ModelAddWrite &write) {
    return the_write(
        [&old, &write](WrittenEdit &written) { return add_a_model(old, write, &written.delta, &written.problem); });
}

WrittenEdit a_model_removed(const EditData &old, std::size_t at) {
    return the_write(
        [&old, at](WrittenEdit &written) { return remove_a_model(old, at, &written.delta, &written.problem); });
}

WrittenEdit a_model_moved(const EditData &old, std::size_t from, std::size_t to) {
    return the_write([&old, from, to](WrittenEdit &written) {
        return move_a_model(old, from, to, &written.delta, &written.problem);
    });
}

void note_the_write(WriteAccount &account, WrittenEdit &written) { account.push_back(std::move(written.delta)); }

}
}
