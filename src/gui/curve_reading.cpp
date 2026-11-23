#include "gui/curve_reading.h"

namespace mmdm {
namespace gui {

const char *curve_subject_name(CurveSubject subject) {
    switch (subject) {
    case CurveSubject::Bone:
        return "bone";
    case CurveSubject::Camera:
        return "camera";
    case CurveSubject::NoCurve:
        return "no_curve";
    case CurveSubject::None:
        break;
    }
    return "none";
}

}
}
