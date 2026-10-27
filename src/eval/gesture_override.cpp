#include "eval/gesture_override.h"

#include "core/env.h"

#include <cstdio>
#include <cstring>

namespace mmdm {

bool gesture_override_ignores_the_model() {
    static const bool injected = [] {
        const char *text = environment("MMDM_GESTURE_IGNORE_MODEL");
        const bool on = text != nullptr && std::strcmp(text, "1") == 0;
        if (on) {
            std::fprintf(stderr,
                         "[WARN] $MMDM_GESTURE_IGNORE_MODEL=1 is injected: a candidate pose is applied to EVERY model"
                         " of the scene, the way it was before the candidate knew which model it belongs to."
                         " This is a TEST INJECTION (the counter-proof of 'the candidate belongs to one model'),"
                         " not a normal path.\n");
            std::fflush(stderr);
        }
        return on;
    }();
    return injected;
}

}
