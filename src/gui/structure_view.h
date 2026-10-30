#pragma once

#include "session/gizmo.h"

#include <QtCore/QObject>
#include <QtWidgets/QTreeWidget>

#include <cstddef>
#include <functional>
#include <string>
#include <utility>
#include <vector>

class QKeyEvent;
class QTreeWidgetItem;

namespace mmdm {
namespace gui {

class AppSession;

class StructureTree : public QTreeWidget {
  public:
    explicit StructureTree(QWidget *parent = nullptr);

    long long delete_keys_ignored() const { return delete_keys_ignored_; }

    //   表头的宽度是这条横向滚动条的唯一来源：改完宽度让它自己重算那几格，读数才不会落后一拍。
    void sync_the_scroll_ranges() { updateGeometries(); }

  protected:
    void keyPressEvent(QKeyEvent *event) override;

  private:
    long long delete_keys_ignored_ = 0;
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

    explicit StructureView(StructureTree *tree);

    static const char *tree_object_name() { return "mmdm_structure_tree"; }

    void refresh(AppSession &session);

    //   一次点击怎么改集合：普通点击替换，Ctrl 加选，Shift 从锚点连选（由控件自己的当前行算出那一段）。
    Activation activate(const std::string &identity, SelectMode mode = SelectMode::Replace);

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
        //   控件自己画成选中的那几行：这一格量的是画出来的东西，与会话那一格成对读。
        std::size_t selected_rows = 0;
        std::vector<std::string> selected_row_identities;
        //   主选中那一行另带的那一格（字重），以及它落在哪一行。
        std::size_t main_mark_rows = 0;
        std::string main_mark_identity;
        int indentation = 0;
        std::vector<RowIndent> row_indents;
        std::string session_selected_identity;
        bool selection_matches_the_session = false;
        std::size_t row_model_rows = 0;
        bool identities_match_the_row_model = false;
        //   这一份行模型是哪一版：会话手里那一格被拼了几次（两块视图读同一格，所以两边报的是同一个数）。
        long long row_model_builds = 0;
        long long delete_keys_ignored = 0;
        Columns columns;
        int columns_total = 0;
        int panel_width = 0;
        int first_column_x = 0;
        Scrollbar hscroll;
        std::vector<ElidedName> elided_names;
    };
    LiveReading live_reading(AppSession &session);

    void set_row_clicked(std::function<void(const std::string &identity, SelectMode mode)> callback) {
        callback_ = std::move(callback);
    }
    bool wired() const { return static_cast<bool>(callback_); }

  private:
    QTreeWidgetItem *item_of(const std::string &identity) const;
    std::vector<QTreeWidgetItem *> all_items() const;
    void notify(const std::string &identity, SelectMode mode);
    void notify_a_click(QTreeWidgetItem *current, QTreeWidgetItem *previous);
    void notify_a_range(QTreeWidgetItem *current, QTreeWidgetItem *previous);
    void sync_selection(AppSession &session);

    StructureTree *tree_ = nullptr;
    bool updating_ = false;
    std::function<void(const std::string &, SelectMode)> callback_;
};

//   一条读数里那几格：活控件自己的行序 / 可见行 / 折叠了哪几组 / 当前行 / 与会话选中的那一行是不是同一行。
std::string structure_reading_json(const std::string &surface, const StructureView::LiveReading &reading);

}
}
