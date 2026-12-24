import mmdm.types;
#include "core/external_parent.h"

namespace mmdm {

void VectorElementBytes<ExternalParentKeyframe>::write(CanonicalBytes &out, const ExternalParentKeyframe &value) {
    out.i64(value.frame);
    out.i64(value.target_model);
    out.text(value.target_bone);
}

void VectorElementBytes<ExternalParentTrackValue>::write(CanonicalBytes &out, const ExternalParentTrackValue &value) {
    out.text(value.node_name);
    out.identity(value.keyframes.identity());
}

//   The step read this track wants: the last record at or before the frame holds, and a frame before every record holds
//   nothing - it does not read the first record, because a record says where the node hangs on FROM its frame.
ExternalParentReading external_parent_at(const ExternalParentTrackValue &track, FrameIndex frame) {
    ExternalParentReading out;
    if (track.keyframes.empty())
        return out;
    const KeyNeighbourhoodOf<ExternalParentKeyframe> near = track.keyframes.neighbourhood_of(frame);
    if (near.at_or_before == nullptr || !near.at_or_before->has_a_target())
        return out;
    out.bound = true;
    out.target_model = near.at_or_before->target_model;
    out.target_bone = near.at_or_before->target_bone;
    return out;
}

}
