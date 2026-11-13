#include "eval/motion_edit.h"

#include <string>

namespace mmdm {
namespace {

// 通道名就是 VMD 那四条通道，顺序与 64 字节块里的通道顺序一致。
constexpr const char *kChannelNames[4] = {"translation_x", "translation_y", "translation_z", "rotation"};

}

const char *bone_curve_channel_name(BoneCurveChannel channel) { return kChannelNames[static_cast<int>(channel)]; }

bool bone_curve_channel_from_name(const std::string &name, BoneCurveChannel *out) {
    for (int channel = 0; channel < 4; channel++) {
        if (name == kChannelNames[channel]) {
            if (out != nullptr)
                *out = static_cast<BoneCurveChannel>(channel);
            return true;
        }
    }
    return false;
}

}
