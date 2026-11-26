#pragma once

#include "core/key_types.h"
#include "session/row_identity.h"

#include <array>
#include <cstddef>
#include <string>

namespace mmdm {
namespace gui {

//   The row a key stands on decides what its curve is: a bone key and the scene camera's key carry one, every other row
//   carries none, and a window with no key in hand stands on nothing.
enum class CurveSubject { None, Bone, Camera, NoCurve };
const char *curve_subject_name(CurveSubject subject);

//   The most channels one key carries (the camera's six); a bone key carries the first four.
constexpr std::size_t kCurveChannelLimit = 6;

struct CurveChannel {
    std::string name;
    InterpolationCurve curve;
    bool operator==(const CurveChannel &other) const {
        return name == other.name && curve.x1 == other.curve.x1 && curve.y1 == other.curve.y1 &&
               curve.x2 == other.curve.x2 && curve.y2 == other.curve.y2;
    }
};

//   One key's curve as the window reads it: the address of the key, the segment the curve belongs to (the key before it
//   up to it), the four numbers of every channel, and whether the key still carries the interpolation block the file
//   gave it. The camera has no file block, so that pair of cells stays false for it.
struct CurveReading {
    bool visible = false;
    bool editable = false;
    CurveSubject subject = CurveSubject::None;
    //   The row the key stands on, as the identity it is: this reading is compared against the next one on every
    //   publish, and two readings of one row are equal as four numbers.
    values::RowIdentity row;
    int model = -1;
    std::string model_identity;
    std::string name;
    int key_frame = -1;
    //   The greatest frame of the same row below the key's: the segment this curve governs starts there, and a first key
    //   has none.
    int previous_key_frame = -1;
    int selected_keys = 0;
    int records = 0;
    bool has_file_block = false;
    bool from_file = false;
    int channels = 0;
    std::array<CurveChannel, kCurveChannelLimit> curves{};
    std::string title;
    std::string problem;
    bool operator==(const CurveReading &) const = default;
};

}
}
