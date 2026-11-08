#pragma once

#include "core/edit_values.h"
#include "core/model_asset.h"

namespace mmdm {

//   The two roads between the file's own shape and the value a session holds, and the only two: one turns a motion the
//   reader produced into the value, the other turns a value into the shape the writer encodes. Nothing else converts,
//   because the exchange shape is what a file is and the value is what an edit is.
MotionValue the_value_of_a_loaded_motion(const Motion &loaded);
Motion the_motion_a_draft_writes(const MotionValue &value);

//   The canonical order of one track's records: frame ascending, and two records at one frame decided by the record
//   they came from (a key an edit wrote carries none and comes after the ones a file carried).
template <class Key> bool the_frame_key_order(const Key &a, const Key &b) { return a.frame < b.frame; }

template <class Key> bool the_canonical_key_order(const Key &a, const Key &b) {
    if (a.frame != b.frame)
        return a.frame < b.frame;
    const bool a_from_a_file = a.file_record >= 0;
    const bool b_from_a_file = b.file_record >= 0;
    if (a_from_a_file != b_from_a_file)
        return a_from_a_file;
    return a.file_record < b.file_record;
}

}
