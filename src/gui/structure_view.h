#pragma once

#include "gui/selection_paint.h"
#include "operators/registry.h"
#include "session/gizmo.h"

#include <QtCore/QElapsedTimer>
#include <QtCore/QItemSelectionModel>
#include <QtCore/QObject>
#include <QtCore/QRect>
#include <QtWidgets/QTreeWidget>

#include <cstddef>
#include <functional>
#include <memory>
#include <string>
#include <utility>
#include <vector>

class QAction;
class QContextMenuEvent;
class QEvent;
class QFont;
class QKeyEvent;
class QMenu;
class QMouseEvent;
class QPainter;
class QPoint;
class QStyleOptionViewItem;
class QTreeWidgetItem;

namespace mmdm {

namespace gui {

//   这一格是本视图对这一行的那一句判定（三档与颜色只在 gui/selection_paint.h 一处）：
//   画底色、定字重与读数问的都是它，判定没有第二份。
using RowPaint = SelectionPaint;

//   右键菜单的一项：它读的是既有那一件事的稳定名字（一个动作行，或一条算子）、给人看的那一句，
//   以及菜单此刻摆出来的那三格。三格与菜单栏那一行读的是同一格，所以两处不会各说一句。
struct RowMenuItem {
    std::string name;
    std::string label;
    bool enabled = true;
    bool checkable = false;
    bool checked = false;
};

//   在那一行上按下右键的那一次读数：这一行在不在、菜单开没开、开着哪几项、这一步选了第几项、落到了哪条命令。
struct RowMenu {
    bool found = false;
    std::string identity;
    bool opened = false;
    std::vector<RowMenuItem> items;
    int chosen = -1;
    std::string landed;
};

class StructureTree : public QTreeWidget {
  public:
    explicit StructureTree(QWidget *parent = nullptr);

    long long delete_keys_ignored() const { return delete_keys_ignored_; }
    //   展开符号那一格被按了几次，其中几次真的换了展开状态。
    long long indicator_presses() const { return indicator_presses_; }
    long long indicator_toggles() const { return indicator_toggles_; }

    //   表头的宽度是这条横向滚动条的唯一来源：改完宽度让它自己重算那几格，读数才不会落后一拍。
    void sync_the_scroll_ranges() { updateGeometries(); }

    //   展开符号那一格：这一行自己的内容左沿往左一格（没有子项的行走不画符号，也就没有这一格）。
    QRect indicator_cell(const QModelIndex &index) const;
    //   这一行文字的左沿与宽：左沿是样式给文字的那一格的左沿，宽是这一行自己的字量出来的宽。
    QRect text_rect(const QModelIndex &index, const QFont &font) const;
    //   这一行被画成什么：整棵树只有一个判定（见 RowPaint），底色的画家与读数都问这一句。
    RowPaint paint_of(const std::string &identity) const;
    //   整组选中与当家的那一行：一次刷新交进来一份，画与读数都从这一份读。
    void set_the_selection(std::vector<std::string> members, std::string main);
    //   把一次点按交给控件自己（算子的"点一下组行"用的就是这个）：同一个格子上紧跟着的上一次点按
    //   按平台的做法翻成双击，与真的连点是同一条路。
    void click_the_indicator(const QModelIndex &index);
    //   那一行的菜单从哪来：一项一项问窗口，选中的那一项也交回窗口。菜单只作用于问出来的那一行。
    void set_the_menu(std::function<std::vector<RowMenuItem>(const std::string &identity)> items,
                      std::function<void(const std::string &name, const std::string &identity)> chosen);
    //   把那一行的菜单搭起来并挂到屏幕上，返回菜单自己握着的那几项。
    std::vector<RowMenuItem> show_the_menu(const std::string &identity, const QPoint &at);
    //   在那一点上开菜单：真的右键事件与探针那一扇门都走这一处（落哪一行由 indexAt 说）。
    void open_the_menu_at(const QPoint &at);
    //   刚搭出来的那一份（open_the_menu_at 每叫一次先清空）：探针那一扇门读它，不从屏幕上猜。
    const std::vector<RowMenuItem> &the_menu_now() const { return menu_now_; }
    bool choose_the_menu_item(int index);
    void close_the_menu();

  protected:
    void contextMenuEvent(QContextMenuEvent *event) override;
    void keyPressEvent(QKeyEvent *event) override;
    void mousePressEvent(QMouseEvent *event) override;
    void mouseDoubleClickEvent(QMouseEvent *event) override;
    //   控件自己不留选中态：这一格对每一次点击与每一次落当前行都说"不动选中表"，画选中的只有那一处。
    QItemSelectionModel::SelectionFlags selectionCommand(const QModelIndex &index,
                                                         const QEvent *event = nullptr) const override;
    void drawRow(QPainter *painter, const QStyleOptionViewItem &option, const QModelIndex &index) const override;

  private:
    //   按到符号那一格上就只切换展开：返回真表示这一下被这一格吃掉了。
    bool press_the_indicator(const QPoint &position);

    std::vector<std::string> the_members_;
    std::string the_main_;
    std::function<std::vector<RowMenuItem>(const std::string &)> menu_items_;
    std::function<void(const std::string &, const std::string &)> menu_chosen_;
    std::unique_ptr<QMenu> menu_;
    std::vector<RowMenuItem> menu_now_;
    long long delete_keys_ignored_ = 0;
    long long indicator_presses_ = 0;
    long long indicator_toggles_ = 0;
    QElapsedTimer since_the_last_press_;
    QPoint the_last_press_at_;
};

class StructureView : public QObject {
  public:
    enum class Activation { Unknown, Selected, Folded };

    static constexpr int kDefaultObjectWidth = 150;
    static constexpr int kDefaultKindWidth = 100;
    static constexpr int kDefaultKeysWidth = 60;
    static constexpr int kMinColumnWidth = 24;
    static constexpr int kMaxColumnWidth = 4000;
    //   一级缩进的像素数：三级树（模型 -> 表示枠组 -> 骨）因此一共退 2 格。
    static constexpr int kIndentation = 6;

    struct Columns {
        int object = kDefaultObjectWidth;
        int kind = kDefaultKindWidth;
        int keys = kDefaultKeysWidth;
    };

    struct Scrollbar {
        int minimum = 0;
        int maximum = 0;
        int page_step = 0;
        int value = 0;
    };

    //   名字那一栏装不下的行：完整名字与它此刻带着的悬停提示。
    struct ElidedName {
        std::string identity;
        std::string name;
        std::string tooltip;
    };

    //   一行此刻退了多少像素：量的是控件画出来的那一格，不是把层级再算一遍。
    struct RowIndent {
        std::string identity;
        int indent = 0;
    };

    //   一行被画成什么，以及这一行的字是不是加粗：两格都从控件那一句判定来，不是另写一份规则。
    struct PaintedRow {
        std::string identity;
        RowPaint paint = RowPaint::None;
        bool bold = false;
    };

    explicit StructureView(StructureTree *tree);

    static const char *tree_object_name() { return "mmdm_structure_tree"; }

    //   一次刷新把两条读数的答案交进来：行模型那一份与状态那一份。控件只持这一份，
    //   过期与否由状态答案自己那一格说（读一次不动，会话改一次长一格）。
    void refresh(const OperatorAnswer &rows, const OperatorAnswer &state);
    //   语言换了：这一份答案里的那几行文字按新的一栏重画一遍，答案本身不改。
    void retranslate();

    //   一次点击怎么改集合：普通点击替换，Ctrl 加选，Shift 从锚点连选（由控件自己的当前行算出那一段）。
    Activation activate(const std::string &identity, session::SelectMode mode = session::SelectMode::Replace);

    //   右键那一扇门：先把这一行按控件自己的默认落成当前行（与真的右键同一条路），再问它那一行的菜单；
    //   item 给了就选第几项（0 起）。探针与无头那一跑走它，真的右键走 contextMenuEvent，两处搭的是同一张菜单。
    RowMenu open_the_menu(const std::string &identity, int item = -1);
    void set_the_row_menu(std::function<std::vector<RowMenuItem>(const std::string &identity)> items,
                          std::function<void(const std::string &name, const std::string &identity)> chosen);

    bool send_key(int key);

    //   三栏此刻的宽度读的是表头自己的那三格，不另记一份（手拖与算子走的是同一条路）。
    Columns columns() const;
    //   把三栏收进能画出来的范围再交给表头；返回这一次真的变了的格数。
    int set_columns(int object, int kind, int keys);

    struct LiveReading {
        std::size_t rows = 0;
        std::size_t visible_rows = 0;
        std::vector<std::string> identities;
        std::vector<std::string> folded;
        bool has_selection = false;
        std::string selected_identity;
        //   整组选中的行（主线在最后）：会话那一格身份数组的读者，不是第二处住址。
        std::vector<std::string> selected_identities;
        //   有底色（主选中与成员）的那几行，以及当家的那一行：两格都读控件那一句判定。
        std::size_t selected_rows = 0;
        std::vector<std::string> selected_row_identities;
        std::size_t main_mark_rows = 0;
        std::string main_mark_identity;
        //   每一行被画成什么、字是不是加粗：与画家同一句判定，一行一格。
        std::vector<PaintedRow> row_paints;
        int indentation = 0;
        std::vector<RowIndent> row_indents;
        std::string session_selected_identity;
        bool selection_matches_the_session = false;
        std::size_t row_model_rows = 0;
        bool identities_match_the_row_model = false;
        //   这一份行模型是哪一版：会话手里那一格被拼了几次（两块视图读同一格，所以两边报的是同一个数）。
        long long row_model_builds = 0;
        long long delete_keys_ignored = 0;
        //   当前行退到哪一格，以及它左边那两格（展开符号那一格、文字的左沿与宽）：读的是控件自己
        //   量出来的矩形，不是把缩进与列宽再算一遍。
        int indent_px = -1;
        QRect indicator_rect;
        QRect text_rect;
        long long indicator_presses = 0;
        long long indicator_toggles = 0;
        Columns columns;
        int columns_total = 0;
        int panel_width = 0;
        int first_column_x = 0;
        Scrollbar hscroll;
        std::vector<ElidedName> elided_names;
    };
    LiveReading live_reading() const;

    void set_row_clicked(std::function<void(const std::string &identity, session::SelectMode mode)> callback) {
        callback_ = std::move(callback);
    }
    bool wired() const { return static_cast<bool>(callback_); }

  private:
    QTreeWidgetItem *item_of(const std::string &identity) const;
    std::vector<QTreeWidgetItem *> all_items() const;
    void notify(const std::string &identity, session::SelectMode mode);
    void notify_a_click(QTreeWidgetItem *current, QTreeWidgetItem *previous);
    void notify_a_range(QTreeWidgetItem *current, QTreeWidgetItem *previous);
    void write_the_row_texts(const session::RowModel &rows) const;
    void sync_the_selection();

    StructureTree *tree_ = nullptr;
    bool updating_ = false;
    std::function<void(const std::string &, session::SelectMode)> callback_;
    OperatorAnswer the_rows_;
    OperatorAnswer the_state_;
};

//   一条读数里那几格：活控件自己的行序 / 可见行 / 折叠了哪几组 / 当前行 / 与会话选中的那一行是不是同一行。
std::string structure_reading_json(const std::string &surface, const StructureView::LiveReading &reading);

}
}
