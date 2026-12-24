#pragma once

import mmdm.gizmo;
import mmdm.operator_base;
import mmdm.session;

import mmdm.merkle;
import mmdm.operator_values;

#include <string>

namespace mmdm {
namespace session {

//   一张画面（一批字节）的值：装配交出来的就是它，交出去之后谁也不欠谁。
struct AppViewport {
    bool attempted = false;
    bool ok = false;
    bool nothing_to_draw = false;
    std::string problem;
    int frame = 0;
    int width = 0, height = 0;
    ViewportScene scene;
};

//   一张画面的版本：装配这一次会拿到的那一份请求（帧与叠加层那几格），加上它要的姿势、世界与编辑数据，
//   以及它被看着时的那一份相机。每一格都是它那个主人已有的号 —— 帧在会话的游标上，姿态号与步数在求值器
//   与物理世界上，编辑版本在编辑数据上，相机摘要是相机那一处算的 —— 所以"这一张会不会变"不另记一格计数器，
//   这里只是把它们一起读一遍。宽高比不在里面：它属于交画面那一半。
struct AppPictureVersion {
    //   这一张图是照着哪一份视图画的：视图的画面投影（游标、选择、候选、附着、编辑器相机与显示开关），
    //   不是抄下来的几格。
    Identity view;
    long long pose = 0;
    long long world_steps = 0;
    //   这一张图是哪一份编辑数据画出来的：那份值的身份。
    Identity edit;
    std::string camera;
    bool same_version(const AppPictureVersion &other) const {
        return view == other.view && pose == other.pose && world_steps == other.world_steps && edit == other.edit &&
               camera == other.camera;
    }
};

}
}
