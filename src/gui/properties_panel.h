#pragma once

#include <QtCore/QString>

#include <cstddef>
#include <functional>
#include <map>
#include <string>

class QDoubleSpinBox;
class QLabel;
class QWidget;

namespace mmdm {
namespace gui {

class AppSession;

class PropertiesPanel {
public:
    explicit PropertiesPanel(QWidget *body);
    ~PropertiesPanel();

    static const char *body_object_name() { return "mmdm_properties_body"; }
    static const char *state_label_object_name() { return "mmdm_properties_state"; }
    static std::string field_object_name(const std::string &component);

    void refresh(AppSession &session);

    bool commit_field(const std::string &component, double value);

    struct LiveFields {
        bool has_bone = false;                     // 那些框现在是"有东西可显示"的状态吗（enabled）
        int bone = -1;
        std::string bone_name;
        int frame = -1;
        std::size_t fields = 0;                    // 建出来的数值框个数（= pose_components().size()）
        std::vector<std::pair<std::string, double>> values;   // 按名字现读（与结论逐字可比）
        std::string pose_line;                     // 位姿那一行的**原文**（"骨 #2 '支点' 第 0 帧…"）
        std::string problem;                       // 读不出来时的点名（没选中骨时那一行就是它）
    };
    LiveFields live_fields() const;

    void set_edit_callback(std::function<void(const std::string &component, double value)> callback) {
        callback_ = std::move(callback);
    }
    bool wired() const { return static_cast<bool>(callback_); }
    void clear_edit_callback() { callback_ = nullptr; }

private:
    void fire(const std::string &component, double value);
    void build_fields(QWidget *body);
    void set_state_text(const QString &text);

    QWidget *body_ = nullptr;
    QLabel *state_label_ = nullptr;      // 票 01 的那一格（mmdm_properties_state）
    QLabel *pose_label_ = nullptr;       // 位姿那一行（"骨 #2 '支点' 第 0 帧" / "未选中骨"）
    std::map<std::string, QDoubleSpinBox *> fields_;
    std::size_t field_count_ = 0;
    int shown_bone_ = -1;
    std::string shown_bone_name_;
    int shown_frame_ = -1;
    bool refreshing_ = false;
    std::function<void(const std::string &, double)> callback_;
};

}  // namespace gui
}  // namespace mmdm
