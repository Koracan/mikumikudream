#pragma once

#include <QtCore/QObject>
#include <QtCore/QString>

#include <cstddef>
#include <functional>
#include <map>
#include <string>
#include <utility>
#include <vector>

class QCheckBox;
class QDoubleSpinBox;
class QLabel;
class QWidget;

namespace mmdm {

namespace session {
struct AppCameraFraming;
struct AppMorphWeight;
struct AppPose;
struct AppState;
}

namespace gui {

class PropertiesPanel : public QObject {
  public:
    explicit PropertiesPanel(QWidget *body);
    ~PropertiesPanel();

    static const char *body_object_name() { return "mmdm_properties_body"; }
    //   这一格面板自己的最小宽度：里头那七格与形态那一格都摆得下，滚动区与内容读的是同一个数。
    static int minimum_width() { return 320; }
    static const char *state_label_object_name() { return "mmdm_properties_state"; }
    static const char *problem_label_object_name() { return "mmdm_prop_problem"; }
    static const char *bone_section_object_name() { return "mmdm_prop_bone_page"; }
    static const char *transform_section_object_name() { return "mmdm_prop_transform_page"; }
    static const char *morph_section_object_name() { return "mmdm_prop_morph_page"; }
    static const char *camera_section_object_name() { return "mmdm_prop_camera_page"; }
    //   选中的那一条形态的那一格权重：它是这一面板唯一一格形态的数（名字是它的主语，读数在 live_fields）。
    static const char *morph_field_component() { return "morph"; }
    static std::string field_object_name(const std::string &component);

    //  相机那一页的九格（八个数与透视那一格的一半：开关）：名字与闭集住在 eval 那一处声明里。
    static bool is_camera_component(const std::string &component);

    //  面板读的是会话交回来的那几份答案（状态、姿势、形态权重、相机取景），一份一份交进来；
    //  它自己一格都不问会话。
    void refresh(const session::AppState &state, const session::AppPose &pose, const session::AppMorphWeight &morph,
                 const session::AppCameraFraming &framing);
    //  上一份状态答案里选中的那一条形态：落笔那一条算子收的就是这个目标。
    const std::string &selected_morph() const { return selected_morph_; }

    bool commit_field(const std::string &component, double value);

    struct LiveFields {
        bool has_bone = false;
        int bone = -1;
        std::string bone_name;
        int frame = -1;
        std::size_t fields = 0;
        std::vector<std::pair<std::string, double>> values;
        //   与 values 逐格对齐：这一格现在开没开（关掉 = 这一门手势对这根骨不成立）。
        std::vector<bool> enabled;
        std::string pose_line;
        //   面板上那几页各自此刻在不在：页是有主语的，"选择站在谁身上"由会话回答，这里答的是控件的结果。
        struct PageVisibility {
            bool bone = false;
            bool transform = false;
            bool morph = false;
            bool camera = false;
        };
        PageVisibility visible;
        //   形态那一格：选中了哪一条形态、这一格现在拿着什么数（与骨那七格分开报，骨那七格说的是姿势）。
        bool has_morph = false;
        std::string morph;
        double morph_weight = 0.0;
        //   相机那一页：选中场景相机时它显示这一帧的取景（注视点三点、角度三点换成度、距离换成正的、视场角），
        //   外加透视那一格。换算只在这里做一次，数据层仍是弧度与负距离。
        bool has_camera = false;
        std::string camera_line;
        std::vector<std::pair<std::string, double>> camera_values;
        bool camera_perspective = true;
        std::string problem;
    };
    LiveFields live_fields() const;

    //  输入中的预览只喂求值（手势覆盖），落笔才经过写回缝：两条回调分得开，判据才判得出"这一下有没有写"。
    using PreviewCallback = std::function<bool(const std::string &component, double value, std::string *problem)>;
    using CommitCallback = std::function<bool(const std::string &component, double value, std::string *problem)>;
    using CancelCallback = std::function<void()>;

    void set_preview_callback(PreviewCallback callback) { preview_ = std::move(callback); }
    void set_commit_callback(CommitCallback callback) { commit_ = std::move(callback); }
    void set_cancel_callback(CancelCallback callback) { cancel_ = std::move(callback); }
    bool wired() const { return static_cast<bool>(commit_); }
    void clear_edit_callback() {
        preview_ = nullptr;
        commit_ = nullptr;
        cancel_ = nullptr;
    }

    //  这一格里的字与"用户打了这些字"是同一条路：控件自己收下文本、自己发信号，回调照旧从那条路上来。
    bool type_into(const std::string &component, const std::string &text, std::string *problem);
    bool commit(const std::string &component, std::string *problem);
    bool blur(const std::string &component, std::string *problem);
    bool cancel(const std::string &component, std::string *problem);
    bool step(const std::string &component, int steps, std::string *problem);
    //  开关那一格（透视）：翻一下并把新的那一位落笔（一格开关没有"打一半"，所以它没有预览那一步）。
    bool toggle(const std::string &component, std::string *problem);
    std::string field_text(const std::string &component) const;
    std::string holding_component() const { return active_; }

  private:
    //  这一格给人看的数与数据层的数之间那一次换算：只在窗口这一处，两个方向各一句。
    double the_displayed_number(const std::string &component, double data_layer) const;
    double the_data_layer_number(const std::string &component, double displayed) const;
    //  开关那一格被点了一下：它自己先翻过来，这里把那一位落笔（一格开关没有"打一半"的相位）。
    void switched(const std::string &component, bool checked);
    void typed(const std::string &component, const QString &text);
    void stepped(const std::string &component, double value);
    void finished(const std::string &component);
    void restore_the_field(const std::string &component);
    void set_problem(const std::string &problem);
    //   关掉的格子在被驱动时由面板自己按名拒绝：不把这一下交给会话，于是那句"change number ..."不会为了
    //   一个本来就点不动的格子被拼出来（会话那条拒绝仍是 edit_pose 的答案）。
    bool the_cell_is_closed(const std::string &component, std::string *problem);
    //   不在面板上的那一页里的格子同样按名拒绝：一页藏起来之后，它里面那一格收不到键盘，也就写不进一个数。
    bool the_field_is_off_the_panel(const std::string &component, std::string *problem);
    QWidget *the_section_of(const std::string &component) const;
    bool parse(const std::string &component, const std::string &text, double *value, std::string *problem) const;
    void build_fields(QWidget *body);
    void build_morph_field(QWidget *body);
    void build_camera_fields(QWidget *body);

    QWidget *body_ = nullptr;
    QLabel *state_label_ = nullptr;
    QLabel *pose_label_ = nullptr;
    QLabel *problem_label_ = nullptr;
    QWidget *bone_section_ = nullptr;
    QWidget *transform_section_ = nullptr;
    QWidget *morph_section_ = nullptr;
    QWidget *camera_section_ = nullptr;
    QLabel *morph_label_ = nullptr;
    QLabel *camera_label_ = nullptr;
    QCheckBox *camera_perspective_ = nullptr;
    std::string shown_morph_;
    std::string selected_morph_;
    bool shown_camera_ = false;
    std::map<std::string, QDoubleSpinBox *> fields_;
    std::map<std::string, std::string> typed_;
    std::map<std::string, double> shown_;
    std::map<std::string, bool> dirty_;
    //   关掉的那几格为什么关：这一格自己的答案里要说得出来（与开合同一处判定算出来的那一句）。
    std::map<std::string, std::string> closed_;
    bool pose_ok_ = false;
    std::size_t field_count_ = 0;
    int shown_bone_ = -1;
    std::string shown_bone_name_;
    int shown_frame_ = -1;
    bool refreshing_ = false;
    std::string active_;
    std::string problem_;
    PreviewCallback preview_;
    CommitCallback commit_;
    CancelCallback cancel_;
};

}
}
