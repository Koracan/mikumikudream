#pragma once

#include "session/gizmo_session.h"
#include "core/merkle.h"
#include "session/session_cache.h"

#include <functional>
#include <memory>
#include <string>

namespace mmdm {
namespace session {

class TimelineSession;

//   选中的那个键：行身份 + 帧。它跟着项目走：算子可读写、不进撤销栈、不进工程文件、也不跨项目。
struct AppSelectedKey {
    bool present = false;
    std::string row;
    int frame = -1;
};

//  项目层：会随项目一起消失的东西都住在这里，层由会话持有，于是换一个项目就是换掉整层。机器层（宿主事实、
//  看的方式、跑的方式、手里那张画面、手势层数）不在里面；层永远有一份时间线会话，所以"没有项目"不在这里表达。
class ProjectLayer {
  public:
    //  层里那几格有三个外面的读者：拾取会话写控制器值时借的那一份会话、叠加层那个显示开关，以及视角附着
    //  （后两格在机器层，层只拿读者，不留第二份）。
    struct Hosting {
        mmdm::Session &the_operator_session;
        std::function<bool()> overlay_switch;
        std::function<bool()> view_attachment;
    };

    ProjectLayer(const Hosting &hosting, std::unique_ptr<TimelineSession> timeline, const GizmoSessionRequest &request);
    ~ProjectLayer();
    ProjectLayer(const ProjectLayer &) = delete;
    ProjectLayer &operator=(const ProjectLayer &) = delete;

    TimelineSession &timeline() { return *timeline_; }
    const TimelineSession &timeline() const { return *timeline_; }
    //  选择（骨 / 形态 / 行）住在拾取会话里，拾取会话跟着它那一份时间线会话走：换人时一起换掉，不必重新指向。
    GizmoSession &gizmo() { return gizmo_; }
    const GizmoSession &gizmo() const { return gizmo_; }

    AppSelectedKey selected_key() const { return selected_key_; }
    void select_the_key(const AppSelectedKey &key) { selected_key_ = key; }

    const std::string &project_path() const { return project_path_; }
    void the_project_is(const std::string &path) { project_path_ = path; }
    const std::string &format_note() const { return format_note_; }
    void note_the_format(const std::string &note) { format_note_ = note; }
    const std::string &reference_note() const { return reference_note_; }
    void note_the_reference(const std::string &note) { reference_note_ = note; }
    const std::string &frame_note() const { return frame_note_; }
    void note_the_frame(const std::string &note) { frame_note_ = note; }

    //   \u5b58\u76d8\u70b9\u662f\u4e00\u4efd\u7f16\u8f91\u6570\u636e\u7684\u8eab\u4efd\uff1a\u810f\u4e0e\u4e0d\u810f\u5c31\u662f\u8fd9\u4e24\u4e2a\u5b57\u8282\u4e32\u76f8\u4e0d\u76f8\u7b49\u3002
    const Identity &save_point_edit_version() const { return save_point_edit_version_; }
    void note_the_save_point(const Identity &version) { save_point_edit_version_ = version; }

    SessionCache &cache() const { return cache_; }

    long long session_generation() const { return session_generation_; }
    //  会话内的每一次"这一份变了"取下一个号：层与层之间因此一定不同，而这一层不记别层的号。
    void note_the_generation_moved();

    bool playing() const { return playing_; }
    void note_the_playback(bool playing) { playing_ = playing; }

  private:
    std::unique_ptr<TimelineSession> timeline_;
    GizmoSession gizmo_;
    AppSelectedKey selected_key_;
    std::string project_path_;
    std::string format_note_;
    std::string reference_note_;
    std::string frame_note_;
    Identity save_point_edit_version_;
    mutable SessionCache cache_;
    long long session_generation_ = 0;
    bool playing_ = false;
};

}
}
