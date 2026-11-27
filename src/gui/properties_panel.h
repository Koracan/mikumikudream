#pragma once

#include "gui/curve_reading.h"
#include "gui/panel_fields.h"
#include "gui/reading_text.h"

#include <QtCore/QAbstractListModel>
#include <QtCore/QObject>
#include <QtCore/QSortFilterProxyModel>
#include <QtCore/QString>
#include <QtCore/QStringList>

#include <functional>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {

class CurveSection;

//   The panel's cells, one row each: which cell it is, the page it stands on, the words it shows, whether it can be
//   typed into and the label the row above it prints. The panel's own reading and the delegates the scene draws read
//   this one table; no cell of the panel is kept anywhere else.
class PropertiesModel : public QAbstractListModel {
    Q_OBJECT
  public:
    enum Role { ComponentRole = Qt::UserRole + 1, ValueRole, TextRole, EnabledRole, PageRole, LabelRole };

    struct Row {
        std::string component;
        std::string page;
        double value = 0.0;
        std::string text;
        bool enabled = false;
        std::string label;
    };

    explicit PropertiesModel(QObject *parent = nullptr);

    int rowCount(const QModelIndex &parent = QModelIndex()) const override;
    QVariant data(const QModelIndex &index, int role) const override;
    QHash<int, QByteArray> roleNames() const override;

    void show_rows(std::vector<Row> rows);

    int rows() const { return static_cast<int>(rows_.size()); }
    const Row *row(int row) const;
    //   The row one component stands on, or -1: a component this table does not carry is not a cell of this panel.
    int row_of(const std::string &component) const;
    //   The words and the number one cell holds, and the write that moves them. A write says which roles moved, so a
    //   delegate that stands on one of them is told once.
    void put_text(int row, const std::string &text);
    void put_value(int row, double value);
    void put_enabled(int row, bool enabled);
    void put_label(int row, const std::string &label);

  private:
    std::vector<Row> rows_;
};

//   One model the external parent cell can hang the selected node on, as the dropdown above the bind stands on it: the
//   identity the record carries and the words the box shows.
struct TargetCandidate {
    std::string model;
    std::string label;
};

//   The properties panel's body: the summary of the session it stands on, the pose of the selection as seven cells, the
//   selected morph's weight, and the scene camera's framing. A cell hands its number to the window, and the window
//   turns it into one call; the panel changes no value itself. It reads two answers (the session's state and the
//   properties of the selection) and keeps no conclusion of its own beside them.
class PropertiesPanel : public QObject {
    Q_OBJECT
    Q_PROPERTY(QObject *model READ model CONSTANT)
    Q_PROPERTY(QObject *poseModel READ pose_model CONSTANT)
    Q_PROPERTY(QObject *morphModel READ morph_model CONSTANT)
    Q_PROPERTY(QObject *cameraModel READ camera_model CONSTANT)
    Q_PROPERTY(QString poseLine READ pose_line_q NOTIFY changed)
    Q_PROPERTY(QString problem READ problem_q NOTIFY changed)
    Q_PROPERTY(QString stateText READ state_text_q NOTIFY changed)
    Q_PROPERTY(QString morphLine READ morph_line_q NOTIFY changed)
    Q_PROPERTY(QString cameraLine READ camera_line_q NOTIFY changed)
    Q_PROPERTY(QString perspectiveLabel READ perspective_label_q NOTIFY changed)
    Q_PROPERTY(bool perspective READ perspective NOTIFY changed)
    Q_PROPERTY(QString ikLabel READ ik_label_q NOTIFY changed)
    Q_PROPERTY(QString ikRecords READ ik_records_q NOTIFY changed)
    Q_PROPERTY(QString ikOnLabel READ ik_on_label_q NOTIFY changed)
    Q_PROPERTY(QString ikOffLabel READ ik_off_label_q NOTIFY changed)
    Q_PROPERTY(QString ikNoneLabel READ ik_none_label_q NOTIFY changed)
    Q_PROPERTY(QString ikState READ ik_state_q NOTIFY changed)
    Q_PROPERTY(bool ikPage READ ik_page_is_shown NOTIFY changed)
    Q_PROPERTY(bool externalParentPage READ external_parent_page_is_shown NOTIFY changed)
    Q_PROPERTY(QString externalParentLabel READ external_parent_label_q NOTIFY changed)
    Q_PROPERTY(QString externalParentText READ external_parent_text_q NOTIFY changed)
    Q_PROPERTY(QString externalParentRecords READ external_parent_records_q NOTIFY changed)
    Q_PROPERTY(QStringList externalParentModelLabels READ external_parent_model_labels_q NOTIFY changed)
    Q_PROPERTY(int externalParentModelIndex READ external_parent_model_index NOTIFY changed)
    Q_PROPERTY(QStringList externalParentBones READ external_parent_bones_q NOTIFY changed)
    Q_PROPERTY(int externalParentBoneIndex READ external_parent_bone_index NOTIFY changed)
    Q_PROPERTY(bool externalParentBound READ external_parent_bound NOTIFY changed)
    Q_PROPERTY(bool externalParentCanBind READ external_parent_can_bind NOTIFY changed)
    Q_PROPERTY(QString externalParentBindLabel READ external_parent_bind_label_q NOTIFY changed)
    Q_PROPERTY(QString externalParentUnbindLabel READ external_parent_unbind_label_q NOTIFY changed)
    Q_PROPERTY(bool bonePage READ bone_page_is_shown NOTIFY changed)
    Q_PROPERTY(bool transformPage READ transform_page_is_shown NOTIFY changed)
    Q_PROPERTY(bool morphPage READ morph_page_is_shown NOTIFY changed)
    Q_PROPERTY(bool cameraPage READ camera_page_is_shown NOTIFY changed)

  public:
    static const char *body_object_name() { return "mmdm_properties_body"; }
    static const char *scroll_bar_name() { return "mmdm_properties_scrollbar"; }

    //   The seven pose cells, then the two rows that are not a pose: the morph weight and the scene camera's numbers.
    static const std::vector<std::string> &components();
    //   The four cells of the curve section, in the order the VMD block carries them. They are not cells a field call
    //   drives: the key's write is the one road a curve takes, so they are named here and nowhere else.
    static const std::vector<std::string> &curve_components();
    static bool is_a_curve_component(const std::string &component);
    static std::string field_object_name(const std::string &component);
    static bool is_a_camera_component(const std::string &component);
    static std::string morph_component();
    //   The three cells that are a choice and not a number: which record the chain whose goal the selection is carries
    //   on this frame. Their names are the words the cells stand for, so a cell's box is asked for by what it says.
    static constexpr const char *ik_on_component() { return "ik_on"; }
    static constexpr const char *ik_off_component() { return "ik_off"; }
    static constexpr const char *ik_none_component() { return "ik_none"; }
    //   The external parent cell: the two boxes that say what this frame is (the state it reads and the frames the
    //   node's track carries records on), the two dropdowns a bind names its target by, and the two cells that ask for
    //   one write each. Their names are the words the cells stand for, so a cell's box is asked for by what it says.
    static constexpr const char *external_parent_state_component() { return "external_parent_state"; }
    static constexpr const char *external_parent_records_component() { return "external_parent_records"; }
    static constexpr const char *external_parent_model_component() { return "external_parent_model"; }
    static constexpr const char *external_parent_bone_component() { return "external_parent_bone"; }
    static constexpr const char *external_parent_bind_component() { return "external_parent_bind"; }
    static constexpr const char *external_parent_unbind_component() { return "external_parent_unbind"; }
    //   The number a person reads turned back into the number the data layer stores: the inverse of the conversion the
    //   panel applies to every cell it fills. A call that writes a field starts from what the cell shows, so the door is
    //   handed the data layer's own spelling.
    static double as_stored(const std::string &component, double shown);
    //   One notch of a cell, the number one press of its arrow moves it by: the pose and the weight are counts inside
    //   one unit, the camera's framing is whole degrees and whole units.
    static double notch_of(const std::string &component);

    //   Which of the four pages the panel shows right now: a page whose subject the selection does not stand on is not
    //   on the panel at all, title and cells together.
    struct PageVisibility {
        bool bone = false;
        bool transform = false;
        bool morph = false;
        bool camera = false;
    };

    //   One row of the panel as it stands: which cell it is, the number it shows a person (degrees and a positive
    //   distance, not the data layer's radians and negative), and whether the cell can be typed into.
    struct Cell {
        std::string component;
        double value = 0.0;
        bool enabled = false;
        std::string text;
    };

    //   What the panel holds right now, read off its own cells: the answer a script asks for. The pages are the cells'
    //   own visibility, which is not the same question as whether a cell holds a number.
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
        //   The IK switch cell: which chain's goal the selection is, whether that frame drives it, the frames that
        //   carry the chain's record, the line the panel prints them on, and which of the three cells this frame is
        //   (on, off, or none for a frame that carries no record).
        bool ik_shown = false;
        std::string ik_chain;
        std::string ik_bone;
        bool ik_driven = true;
        std::vector<FrameIndex> ik_frames;
        std::string ik_records;
        FrameIndex ik_frame = 0;
        std::string ik_state;
        //   The external parent cell: the node it stands on, the three states it reads (bound, unbound, and a record
        //   whose target is gone), the frames that node's track carries records on, and the two choices a bind names.
        bool external_parent_shown = false;
        std::string external_parent_node;
        std::string external_parent_model_identity;
        FrameIndex external_parent_frame = 0;
        std::string external_parent_state;
        std::string external_parent_text;
        std::vector<FrameIndex> external_parent_frames;
        std::string external_parent_records;
        std::vector<TargetCandidate> external_parent_models;
        std::string external_parent_model;
        std::vector<std::string> external_parent_bones;
        std::string external_parent_bone;
        std::string problem;
    };

    explicit PropertiesPanel(QObject *parent = nullptr);

    void set_preview_callback(std::function<bool(const std::string &, double, std::string *)> callback);
    void set_commit_callback(std::function<bool(const std::string &, double, EditPhase, std::string *)> callback);
    void set_step_callback(std::function<bool(const std::string &, double, std::string *)> callback);
    void set_cancel_callback(std::function<void(const std::string &)> callback);
    //   The bones one model offers as a parent: the cell asks the window for them when the model its dropdown stands on
    //   changes, and the window turns that ask into the call that answers a skeleton.
    void
    set_targets_callback(std::function<void(const std::string &, std::vector<std::string> *, std::string *)> callback);

    //   The panel reads the two answers' own texts: the summary is the state's cells and the numbers are the properties
    //   of the selection, so the panel shows what those answers say instead of a second copy of them.
    void refresh(const std::string &state_reading, const std::string &properties_reading);
    //   The curve of the main selected key: the section draws it and the four cells beside it show its active channel.
    void show_curve(const CurveReading &reading);
    CurveSection *curve() const { return curve_; }
    void retranslate();

    LiveFields live_fields() const;

    std::string selected_morph() const;
    std::string field_text(const std::string &component) const;
    void type_into(const std::string &component, const std::string &text);
    //   What a confirm landed, shown in the cell it was typed in: the box's own six decimals, and past the gate that
    //   keeps a refresh out of a cell holding the keyboard, because this is that confirm and not a refresh.
    void show_confirmed(const std::string &component, double value);
    //   The one place a notch is added to a cell: the number the cell holds moves by the notches handed in, the cell
    //   takes the number it landed on, and the caller hears which one that is. A cell nothing can be typed into has no
    //   number to move.
    bool step_cell(const std::string &component, double notches, double *landed);
    bool commit(const std::string &component, double value, EditPhase phase, std::string *problem);
    //   A sentence the panel shows above its pages: the window ran the script behind one of its cells and that script did
    //   not land, so the cell that was clicked is where the reason stands.
    void show_problem(const std::string &problem);
    bool preview(const std::string &component, double value, std::string *problem);
    //   The candidate the cells were holding is dropped: the number that could not be confirmed never happened.
    void cancel(const std::string &component);

    //   What the scene tells the panel about itself: the cell the keyboard went into (a refresh never rewrites that
    //   one, and the four rotation cells are one number, so one of them holding the keyboard freezes all four), the
    //   words a cell now holds while it is being typed into, the confirm a cell takes, and the camera page's switch.
    Q_INVOKABLE void note_focus(const QString &component, bool holds);
    Q_INVOKABLE void cell_edited(const QString &component, const QString &text);
    Q_INVOKABLE void cell_confirmed(const QString &component);
    Q_INVOKABLE void cell_left(const QString &component);
    Q_INVOKABLE void cell_stepped(const QString &component, double notches);
    //   The word one of the curve's four cells carries, from the catalog by the component's own name: the notation the
    //   plot's two axes are read in, so no language shows that name.
    Q_INVOKABLE QString curve_cell_label(const QString &component) const;
    Q_INVOKABLE void perspective_toggled(bool checked);
    //   The two dropdowns of the external parent cell: an entry picked, by the place it holds in the list the cell was
    //   given. The choice is the panel's own cell and nothing else is told: a bind is the one call that writes.
    Q_INVOKABLE void external_parent_model_chosen(int index);
    Q_INVOKABLE void external_parent_bone_chosen(int index);

    QObject *model() { return model_; }
    QObject *pose_model() { return pose_rows_; }
    QObject *morph_model() { return morph_rows_; }
    QObject *camera_model() { return camera_rows_; }

    QString pose_line_q() const { return QString::fromStdString(pose_line_); }
    QString problem_q() const { return QString::fromStdString(problem_); }
    QString state_text_q() const { return QString::fromStdString(state_text_); }
    QString morph_line_q() const { return QString::fromStdString(morph_line_); }
    QString camera_line_q() const { return QString::fromStdString(camera_line_); }
    QString perspective_label_q() const { return QString::fromStdString(perspective_label_); }
    bool perspective() const { return perspective_; }
    QString ik_label_q() const { return QString::fromStdString(ik_label_); }
    QString ik_records_q() const { return QString::fromStdString(ik_records_); }
    QString ik_on_label_q() const { return QString::fromStdString(ik_on_label_); }
    QString ik_off_label_q() const { return QString::fromStdString(ik_off_label_); }
    QString ik_none_label_q() const { return QString::fromStdString(ik_none_label_); }
    QString ik_state_q() const { return QString::fromStdString(ik_state_); }
    bool ik_page_is_shown() const { return ik_shown_; }
    bool external_parent_page_is_shown() const { return external_parent_shown_; }
    QString external_parent_label_q() const { return QString::fromStdString(external_parent_label_); }
    QString external_parent_text_q() const { return QString::fromStdString(external_parent_text_); }
    QString external_parent_records_q() const { return QString::fromStdString(external_parent_records_); }
    QStringList external_parent_model_labels_q() const;
    int external_parent_model_index() const;
    QStringList external_parent_bones_q() const;
    int external_parent_bone_index() const;
    bool external_parent_bound() const { return external_parent_bound_; }
    bool external_parent_can_bind() const;
    QString external_parent_bind_label_q() const { return QString::fromStdString(external_parent_bind_label_); }
    QString external_parent_unbind_label_q() const { return QString::fromStdString(external_parent_unbind_label_); }
    //   The node this cell stands on and the frame it was read at: the window writes both back as the call that binds
    //   or unbinds names them, so the cell and the call are one node at one frame.
    const std::string &external_parent_node() const { return external_parent_node_; }
    FrameIndex external_parent_frame() const { return external_parent_frame_; }
    const std::string &external_parent_model_identity() const { return external_parent_model_identity_; }
    const std::string &external_parent_chosen_model() const { return external_parent_model_; }
    const std::string &external_parent_chosen_bone() const { return external_parent_bone_; }
    bool bone_page_is_shown() const { return visible_.bone; }
    bool transform_page_is_shown() const { return visible_.transform; }
    bool morph_page_is_shown() const { return visible_.morph; }
    bool camera_page_is_shown() const { return visible_.camera; }

  signals:
    void changed();
    //   One cell's words moved by something other than the keyboard inside it: a refresh, or the confirm a call landed.
    void cell_was_written(const QString &component, const QString &text);

  private:
    void refresh_lines();
    void refresh_cells(const Reading &properties_reading);
    void refresh_external_parent(const Reading &cell);
    void ask_for_the_bones();
    void show_a_number(const std::string &component, double value);
    void show_curve_numbers();
    void put_curve_number(const std::string &component, bool past_the_keyboard);
    bool cell_holds_keyboard(const std::string &component) const;
    bool a_rotation_cell_holds_keyboard() const;
    void say_problem(const std::string &problem);
    void put_text(int row, const std::string &text, bool tell_scene);

    CurveSection *curve_ = nullptr;
    PropertiesModel *model_ = nullptr;
    QSortFilterProxyModel *pose_rows_ = nullptr;
    QSortFilterProxyModel *morph_rows_ = nullptr;
    QSortFilterProxyModel *camera_rows_ = nullptr;
    std::string state_text_;
    Reading state_reading_;
    Reading properties_reading_;
    std::string pose_line_;
    std::string morph_line_;
    std::string camera_line_;
    std::string perspective_label_;
    std::string ik_label_;
    std::string ik_on_label_;
    std::string ik_off_label_;
    std::string ik_none_label_;
    std::string problem_;
    //   The morph this weight cell belongs to: the one the cell was filled from, kept while the cell holds the
    //   keyboard so a click into another row does not move a half-typed number onto another morph.
    std::string morph_cell_belongs_to_;
    std::string focused_;
    //   The cell a Return just closed: the keyboard leaving it right after is that same close arriving again, so the
    //   blur confirms nothing a second time.
    std::string closed_;
    bool perspective_ = false;
    //   The IK switch cell: whether it stands on the panel at all, the state the frame it was read on holds, and the
    //   frames that carry the chain's record with the line that says them.
    bool ik_shown_ = false;
    bool ik_driven_ = true;
    FrameIndex ik_frame_ = 0;
    std::string ik_state_;
    std::string ik_chain_;
    std::string ik_bone_;
    std::vector<FrameIndex> ik_frames_;
    std::string ik_records_;
    //   The external parent cell: whether it stands at all, the node and frame it stands on, the three states it reads,
    //   the frames its track speaks at, the models it could hang on, and which of them and which of their bones the two
    //   dropdowns were last left on. The bone list belongs to the model it was answered for, so a model this scene lost
    //   never leaves another model's bones standing under it.
    bool external_parent_shown_ = false;
    bool external_parent_bound_ = false;
    std::string external_parent_state_;
    std::string external_parent_label_;
    std::string external_parent_text_;
    std::string external_parent_records_;
    std::string external_parent_bind_label_;
    std::string external_parent_unbind_label_;
    std::string external_parent_node_;
    std::string external_parent_model_identity_;
    FrameIndex external_parent_frame_ = 0;
    std::vector<FrameIndex> external_parent_frames_;
    std::vector<TargetCandidate> external_parent_models_;
    std::string external_parent_model_;
    std::string external_parent_bones_for_;
    std::vector<std::string> external_parent_bones_;
    std::string external_parent_bone_;
    PageVisibility visible_;
    std::function<bool(const std::string &, double, std::string *)> preview_;
    std::function<bool(const std::string &, double, EditPhase, std::string *)> commit_;
    std::function<bool(const std::string &, double, std::string *)> step_;
    std::function<void(const std::string &)> cancel_;
    std::function<void(const std::string &, std::vector<std::string> *, std::string *)> targets_;
};

}
}
