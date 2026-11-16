#pragma once

#include <QtCore/QAbstractListModel>
#include <QtCore/QObject>
#include <QtCore/QString>

#include <functional>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {

//   The panel's cells, one row each: which cell it is, the page it stands on, the words it shows and whether it can be
//   typed into. The panel's own reading and the model QML draws read this one table.
class PropertiesModel : public QAbstractListModel {
    Q_OBJECT
  public:
    enum Role { ComponentRole = Qt::UserRole + 1, ValueRole, TextRole, EnabledRole, PageRole };

    struct Row {
        std::string component;
        std::string page;
        double value = 0.0;
        std::string text;
        bool enabled = false;
    };

    explicit PropertiesModel(QObject *parent = nullptr);

    int rowCount(const QModelIndex &parent = QModelIndex()) const override;
    QVariant data(const QModelIndex &index, int role) const override;
    QHash<int, QByteArray> roleNames() const override;

    void show_rows(std::vector<Row> rows);

  private:
    std::vector<Row> rows_;
};

//   The properties panel's body: the summary of the session it stands on, the pose of the selection as seven cells, the
//   selected morph's weight and the scene camera's framing. A cell hands its number to the window and the window turns it
//   into one call; the panel changes no value itself. This ticket carries the surface and the empty page.
class PropertiesPanel : public QObject {
    Q_OBJECT
    Q_PROPERTY(QObject *model READ model CONSTANT)
    Q_PROPERTY(QString poseLine READ pose_line_q NOTIFY changed)
    Q_PROPERTY(QString problem READ problem_q NOTIFY changed)
    Q_PROPERTY(QString stateText READ state_text_q NOTIFY changed)

  public:
    static const char *body_object_name() { return "mmdm_properties_body"; }
    static const char *state_label_name() { return "mmdm_properties_state"; }
    static const char *pose_label_name() { return "mmdm_prop_pose_line"; }
    static const char *bone_page_name() { return "mmdm_prop_bone_page"; }
    static const char *transform_page_name() { return "mmdm_prop_transform_page"; }
    static const char *morph_page_name() { return "mmdm_prop_morph_page"; }
    static const char *camera_page_name() { return "mmdm_prop_camera_page"; }

    static int minimum_width() { return 320; }

    static const std::vector<std::string> &the_components();
    static std::string the_field_object_name(const std::string &component);
    static bool is_a_camera_component(const std::string &component);
    static std::string the_morph_component();
    static double as_stored(const std::string &component, double shown);
    static double the_angle_folded(double degrees);

    struct PageVisibility {
        bool bone = false;
        bool transform = false;
        bool morph = false;
        bool camera = false;
    };

    struct Cell {
        std::string component;
        double value = 0.0;
        bool enabled = false;
        std::string text;
    };

    struct LiveFields {
        std::string pose_line;
        PageVisibility visible;
        std::vector<Cell> values;
        std::string morph;
        double morph_weight = 0.0;
        bool morph_enabled = false;
        std::string morph_text;
        std::string camera_line;
        bool camera_perspective = false;
        std::vector<Cell> camera_values;
        std::string problem;
    };

    explicit PropertiesPanel(QObject *parent = nullptr);

    void set_preview_callback(std::function<bool(const std::string &, double, std::string *)> callback);
    void set_commit_callback(std::function<bool(const std::string &, double, std::string *)> callback);
    void set_cancel_callback(std::function<void()> callback);

    void refresh(const std::string &the_state_reading, const std::string &the_properties_reading);
    void retranslate();

    LiveFields live_fields() const;

    std::string selected_morph() const;
    std::string field_text(const std::string &component) const;
    void type_into(const std::string &component, const std::string &text);
    void show_the_confirmed(const std::string &component, double value);
    bool commit(const std::string &component, double value, std::string *problem);
    bool preview(const std::string &component, double value, std::string *problem);
    void cancel();

    QObject *model();

    QString pose_line_q() const { return QString::fromStdString(pose_line_); }
    QString problem_q() const { return QString::fromStdString(problem_); }
    QString state_text_q() const { return QString::fromStdString(state_text_); }

  signals:
    void changed();

  private:
    PropertiesModel *model_ = nullptr;
    std::string state_text_;
    std::string pose_line_;
    std::string problem_;
    std::function<bool(const std::string &, double, std::string *)> preview_;
    std::function<bool(const std::string &, double, std::string *)> commit_;
    std::function<void()> cancel_;
};

}
}
