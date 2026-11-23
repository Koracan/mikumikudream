#pragma once

#include "gui/curve_reading.h"
#include "gui/language.h"

#include <QtCore/QObject>
#include <QtCore/QPointF>
#include <QtCore/QRectF>
#include <QtCore/QVariantList>

#include <string>

namespace mmdm {
namespace gui {

//   The curve the properties panel shows: the reading of the main selected key, the one channel it is being looked at,
//   the frame the window stands on and the pixels that plot is drawn at. The scene draws and presses with those pixels
//   and computes none of them itself, so the drawing and the hit rule cannot drift apart.
class CurveSection : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool visible READ visible NOTIFY changed)
    Q_PROPERTY(bool editable READ editable NOTIFY changed)
    Q_PROPERTY(bool plotShown READ plot_shown NOTIFY changed)
    Q_PROPERTY(QString subject READ subject_q NOTIFY changed)
    Q_PROPERTY(QString heading READ heading_q NOTIFY changed)
    Q_PROPERTY(QString title READ title_q NOTIFY changed)
    Q_PROPERTY(QString stateLine READ state_line_q NOTIFY changed)
    Q_PROPERTY(QString note READ note_q NOTIFY changed)
    Q_PROPERTY(QString reading READ reading_q NOTIFY changed)
    Q_PROPERTY(int keyFrame READ key_frame NOTIFY changed)
    Q_PROPERTY(int previousKeyFrame READ previous_key_frame NOTIFY changed)
    Q_PROPERTY(int selectedKeys READ selected_keys NOTIFY changed)
    Q_PROPERTY(int records READ records NOTIFY changed)
    Q_PROPERTY(int channels READ channel_count NOTIFY changed)
    Q_PROPERTY(QVariantList channelList READ channel_list NOTIFY changed)
    Q_PROPERTY(QString active READ active_q NOTIFY changed)
    Q_PROPERTY(int x1 READ x1 NOTIFY changed)
    Q_PROPERTY(int y1 READ y1 NOTIFY changed)
    Q_PROPERTY(int x2 READ x2 NOTIFY changed)
    Q_PROPERTY(int y2 READ y2 NOTIFY changed)
    Q_PROPERTY(bool linear READ linear NOTIFY changed)
    Q_PROPERTY(bool all READ all NOTIFY all_changed)
    Q_PROPERTY(QString allLabel READ all_label_q NOTIFY changed)
    Q_PROPERTY(QString linearLabel READ linear_label_q NOTIFY changed)
    Q_PROPERTY(QString copyLabel READ copy_label_q NOTIFY changed)
    Q_PROPERTY(QString pasteLabel READ paste_label_q NOTIFY changed)
    Q_PROPERTY(QRectF plotRect READ plot_rect NOTIFY changed)
    Q_PROPERTY(QPointF point1 READ point1 NOTIFY changed)
    Q_PROPERTY(QPointF point2 READ point2 NOTIFY changed)
    Q_PROPERTY(QPointF cursorPoint READ cursor_point NOTIFY changed)
    Q_PROPERTY(bool cursorShown READ cursor_shown NOTIFY changed)
    Q_PROPERTY(double hitRadius READ hit_radius NOTIFY changed)
    Q_PROPERTY(QVariantList curvePoints READ curve_points NOTIFY changed)
    Q_PROPERTY(int hoveredHandle READ hovered_handle NOTIFY changed)

  public:
    //   The side the plot is drawn at, at most: the scene hands its own width, and the square is the smaller of the two.
    static constexpr int kLargestSide = 240;
    static constexpr double kHitRadius = 8.0;

    explicit CurveSection(QObject *parent = nullptr);

    void show_reading(const CurveReading &reading);
    void show_cursor(int frame);

    const CurveReading &reading() const { return reading_; }
    int frame() const { return frame_; }
    int active_channel() const { return active_; }
    const CurveChannel *active() const;
    bool draft_held() const { return draft_held_; }
    const std::string &draft_component() const { return draft_component_; }

    //   What a hand does to a cell of this section: the number it typed stands as a draft that writes nothing, and a
    //   confirm drops it, because this section writes no key.
    void hold_draft(const std::string &component);
    void drop_draft();

    Q_INVOKABLE void choose_channel(const QString &name);
    Q_INVOKABLE void set_all(bool on);
    //   The square the scene gave the plot: the drawing rectangle, the two handles, the cursor point, the polyline and
    //   the hit radius are all worked out here and nowhere else.
    Q_INVOKABLE void set_plot_extent(int width, int height);
    Q_INVOKABLE void hover_at(double x, double y);
    Q_INVOKABLE void press_at(double x, double y);
    Q_INVOKABLE void release_at(double x, double y);
    Q_INVOKABLE void retranslate();

    bool visible() const { return reading_.visible; }
    bool editable() const { return reading_.editable; }
    bool plot_shown() const;
    QString subject_q() const;
    QString heading_q() const;
    QString title_q() const;
    QString state_line_q() const;
    QString note_q() const { return QString::fromStdString(note()); }
    QString reading_q() const { return QString::fromStdString(reading_line()); }
    int key_frame() const { return reading_.key_frame; }
    int previous_key_frame() const { return reading_.previous_key_frame; }
    int selected_keys() const { return reading_.selected_keys; }
    int records() const { return reading_.records; }
    int channel_count() const { return reading_.channels; }
    QVariantList channel_list() const;
    //   The two words a channel's button carries, from the catalog by the channel's own name: the short one it shows
    //   and the full one it shows on hover.
    static QString channel_label(const std::string &name);
    static QString channel_full_label(const std::string &name);
    QString active_q() const;
    int x1() const { return a_number(0); }
    int y1() const { return a_number(1); }
    int x2() const { return a_number(2); }
    int y2() const { return a_number(3); }
    bool linear() const;
    bool all() const { return all_; }
    QString all_label_q() const { return mmdm::gui::tr("curve.all"); }
    QString linear_label_q() const { return mmdm::gui::tr("curve.linear"); }
    QString copy_label_q() const { return mmdm::gui::tr("curve.copy"); }
    QString paste_label_q() const { return mmdm::gui::tr("curve.paste"); }
    QRectF plot_rect() const;
    QPointF point1() const { return a_handle(1); }
    QPointF point2() const { return a_handle(2); }
    QPointF cursor_point() const;
    bool cursor_shown() const;
    double hit_radius() const { return kHitRadius; }
    QVariantList curve_points() const;
    int hovered_handle() const;

    std::string reading_line() const;
    std::string note() const;

  signals:
    void changed();
    void all_changed();
    //   The key this section was showing is not the key it shows now: the paragraph above the pages is read from its
    //   first line again.
    void address_changed();

  private:
    int a_number(int slot) const;
    QPointF a_handle(int handle) const;
    int handle_at(double x, double y) const;
    QRectF a_plot_rect() const;

    CurveReading reading_;
    int frame_ = 0;
    int active_ = 0;
    int side_ = 0;
    int hovered_ = 0;
    int held_handle_ = 0;
    bool all_ = false;
    bool draft_held_ = false;
    std::string draft_component_;
};

}
}
