#pragma once

#include <QtCore/QHash>
#include <QtCore/QObject>
#include <QtCore/QPointer>
#include <QtCore/QRectF>
#include <QtCore/QVariantList>

#include <cstddef>
#include <deque>
#include <string>
#include <vector>

class QQuickItem;
class QTimer;

namespace mmdm {
namespace gui {

//   The two things this window can have to say, and the one name a script says each of them by.
enum class ToastKind { Info, Failure };
const char *toast_kind_name(ToastKind kind);
ToastKind toast_kind_named(const std::string &name);

//   What this window has to say right now. It stands on the window and not on the interpreter, because the run whose
//   commands module or plugin host did not arrive is exactly the run that most needs to say so. A row carries its
//   stable number, its text and its kind; an informational row also carries a clock that fades it out, and a failure
//   stays until a person closes it. Only kOnScreen rows are on the screen; the rest wait in the order they came.
class ToastStack : public QObject {
    Q_OBJECT
    Q_PROPERTY(QVariantList items READ items NOTIFY items_changed)

  public:
    explicit ToastStack(QObject *parent = nullptr);

    //   The item the rows are drawn in: it is the one place the geometry below is read from, and the scene hands it
    //   over once.
    void settle_on(QQuickItem *layer);

    int raise(const std::string &text, ToastKind kind);
    Q_INVOKABLE void dismiss(int id);

    //   The rows as the scene draws them (a row on its way out is still one), and the reading a script gets, which
    //   lists only the rows that are on the screen now, never a row still waiting for a place.
    QVariantList items() const;
    QVariantList reading() const;

    static constexpr int kInfoMilliseconds = 4000;
    static constexpr int kOnScreen = 3;

  signals:
    void items_changed();

  private:
    struct Row {
        int id = 0;
        std::string text;
        ToastKind kind = ToastKind::Info;
        bool leaving = false;
        double y = 0.0;
    };

    QRectF frame() const;
    double y_above_the_bottom_edge(const QRectF &box, int above_the_bottom) const;
    int index_of(int id) const;
    int live_rows() const;
    int rows_below(std::size_t at) const;
    void fill_a_slot();
    void arm_clock(int id);
    void stop_clock(int id);
    void forget(int id);
    QVariantList listed(bool for_the_scene) const;

    std::vector<Row> rows_;
    std::deque<Row> waiting_;
    QHash<int, QTimer *> clocks_;
    QPointer<QQuickItem> layer_;
    int last_id_ = 0;
};

}
}
