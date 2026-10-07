#include "eval/key_space.h"

namespace mmdm {

Quat key_space_rotation(const Quat& local, const Quat& append, const Quat& base) {
    // 这条式子曾逐字住在折叠算子里：乘的还是那两个共轭、归一化还是落在最后一步。
    // 顺序反过来（或中间多归一化一次）会改最后几位，而折叠算子的产物字节是被钉住的。
    return quat_normalize(quat_mul(local, quat_mul(quat_conjugate(append), quat_conjugate(base))));
}

Vec3 key_space_translate(const Vec3& local, const Vec3& base_translate, const Vec3& append_translate) {
    // 先减 base、再减 append：float32 下这两步的次序与舍入有关，消费端是反着加回去的。
    return local - base_translate - append_translate;
}

}  // namespace mmdm
