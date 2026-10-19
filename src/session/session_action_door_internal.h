//   这一份只给会话库自己的翻译单元看：MMDM_SESSION_LIBRARY 只在 mmdm_session 这个 target 编译时
//   定义（见 src/session/CMakeLists.txt）。库外的人 include 它就编译不过，错误里点出是哪一层。
#if !defined(MMDM_SESSION_LIBRARY)
#error "session/session_action_door_internal.h is internal to the session library: only the session library may include it"
#endif
#ifndef MMDM_SESSION_SESSION_ACTION_DOOR_INTERNAL_H
#define MMDM_SESSION_SESSION_ACTION_DOOR_INTERNAL_H

//   通往会话操作那一族的**唯一一扇门**：app_session.h 里那一处 friend 就是这一份。
//
//   为什么要有这扇门：会话操作（改编辑数据 / 选择 / 游标 / 撤销栈 / 预览 / 工程）不在 AppSession 的
//   公共面上，而 C++ 的 friend 只认**类型** —— "只有声明表里那一行的实现能调它们"这句话于是落成
//   "只有一个类型是朋友"。这个类型自己不做判定、不碰一格数据、也不记一行账：它把 app_session.h
//   里那十八个名字原样转一次手（表里每一行的实现住 session/session_rows.cpp）。
//
//   它为什么住内部头而不是公共头：门要是公共的，库外任何一个翻译单元写一份同名结构就自己给自己开
//   了门。它带着会话库的守卫（库外 include 编不过，诊断点名会话库与 include 这个动作），于是"谁能
//   开这扇门"由那一条编译命令行说，不由注释说。判据是 tests/test_144（守卫）与 tests/test_148（库外
//   调一条会话操作编不过、每一类允许的面编得过）。
#include "session/app_session.h"

#include <string>

namespace mmdm {
namespace gui {

struct SessionLibraryDoor {
    //   行序就是声明表（session/session_decls.h）里 kind=Action 那些行的行序；加一条会话操作 = 表里
    //   加一行、app_session.h 私有面里加一行、这里加一条转发。少一处都编不过。
    static AppOutcome new_project(AppSession& session) { return session.new_project(); }
    static AppOutcome open_model(AppSession& session, const std::string& path) {
        return session.open_model(path);
    }
    static AppOutcome open_motion(AppSession& session, const std::string& path) {
        return session.open_motion(path);
    }
    static AppOutcome open_project(AppSession& session, const std::string& path) {
        return session.open_project(path);
    }
    static AppOutcome save_project(AppSession& session, const std::string& path) {
        return session.save_project(path);
    }
    static AppOutcome export_baked_vmd(AppSession& session, const std::string& path) {
        return session.export_baked_vmd(path);
    }
    //   交互那一路上那根 model 钉子（与声明表里 dump_bones 那一格同一个约定）：省略 = 用会话此刻那个模型。
    static AppOutcome dump_bones(AppSession& session, const std::string& path,
                                 const std::string& model_pin) {
        return session.dump_bones(path, std::string(), model_pin);
    }
    static AppOutcome set_frame(AppSession& session, int frame) { return session.set_frame(frame); }
    static AppOutcome select_bone(AppSession& session, int index) { return session.select_bone(index); }
    static AppOutcome pick(AppSession& session, float px, float py) {
        return session.pick(px, py);
    }
    static AppOutcome select_model(AppSession& session) { return session.select_model(); }
    static AppOutcome edit_pose(AppSession& session, const std::string& component, double value) {
        return session.edit_pose(component, value);
    }
    static AppOutcome keypose(AppSession& session, const std::string& bone_name, int frame) {
        return session.keypose(bone_name, frame);
    }
    static AppOutcome undo(AppSession& session) { return session.undo(); }
    static AppOutcome redo(AppSession& session) { return session.redo(); }
    static AppOutcome set_preview(AppSession& session, const std::string& name) {
        return session.set_preview(name);
    }
    static AppOutcome set_render_device(AppSession& session, const std::string& name) {
        return session.set_render_device(name);
    }
    static AppOutcome reset_physics(AppSession& session) { return session.reset_physics(); }
    static AppOutcome toggle_physics(AppSession& session) { return session.toggle_physics(); }
    //   看的方式那两条（编辑器相机 / 面板显隐）：它们不改编辑数据，是会话上的动作（声明表里
    //   move_camera 与 toggle_panel 那两行）—— 于是外面照样只能经算子够到它们。
    static AppOutcome move_camera(AppSession& session, EditorCameraGesture gesture, float dx, float dy,
                                  int steps) {
        return session.move_camera(gesture, dx, dy, steps);
    }
    static AppOutcome toggle_panel(AppSession& session, AppPanel panel) {
        return session.toggle_panel(panel);
    }
};

}  // namespace gui
}  // namespace mmdm

#endif
