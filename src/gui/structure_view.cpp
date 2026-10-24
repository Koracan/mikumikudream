#include "gui/structure_view.h"

#include "gui/i18n.h"
#include "io/json_writer.h"
#include "session/app_session.h"
#include "session/row_model.h"
#include "session/timeline.h"

#include <QtCore/QCoreApplication>
#include <QtCore/QHash>
#include <QtCore/QString>
#include <QtGui/QKeyEvent>
#include <QtWidgets/QTreeWidgetItem>

#include <functional>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

constexpr int kIdentityRole = Qt::UserRole;
constexpr int kKindRole = Qt::UserRole + 1;

std::string identity_of(const QTreeWidgetItem *item) {
    return item == nullptr ? std::string() : item->data(0, kIdentityRole).toString().toStdString();
}

QString kind_label(const Row &row) {
    switch (row.identity.kind) {
    case RowKind::Model:
        return i18n::tr("structure.kind.model");
    case RowKind::Group:
        if (row.special)
            return i18n::tr("structure.kind.special_frame");
        if (row.identity.tag == "ungrouped")
            return i18n::tr("structure.kind.ungrouped");
        if (row.identity.tag.rfind("morph.", 0) == 0)
            return i18n::tr("structure.kind.morph_category");
        return i18n::tr("structure.kind.display_frame");
    case RowKind::Bone:
        return i18n::tr("structure.kind.bone");
    case RowKind::Morph:
        return i18n::tr("structure.kind.morph");
    case RowKind::Camera:
        return i18n::tr("structure.kind.camera");
    case RowKind::Ik:
        return i18n::tr("structure.kind.ik");
    }
    return QString();
}

}

StructureTree::StructureTree(QWidget *parent) : QTreeWidget(parent) {}

void StructureTree::keyPressEvent(QKeyEvent *event) {
    if (event != nullptr && event->key() == Qt::Key_Delete) {
        //   结构视图只选不删：删除键被接住，什么也不删。
        ++delete_keys_ignored_;
        event->accept();
        return;
    }
    QTreeWidget::keyPressEvent(event);
}

StructureView::StructureView(StructureTree *tree) : tree_(tree) {
    if (tree_ == nullptr)
        return;
    QObject::connect(tree_, &QTreeWidget::currentItemChanged, tree_,
                     [this](QTreeWidgetItem *current, QTreeWidgetItem *) {
                         if (updating_ || current == nullptr)
                             return;
                         notify(identity_of(current));
                     });
}

std::vector<QTreeWidgetItem *> StructureView::all_items() const {
    std::vector<QTreeWidgetItem *> out;
    if (tree_ == nullptr)
        return out;
    std::function<void(QTreeWidgetItem *)> walk = [&](QTreeWidgetItem *item) {
        out.push_back(item);
        for (int index = 0; index < item->childCount(); ++index)
            walk(item->child(index));
    };
    for (int index = 0; index < tree_->topLevelItemCount(); ++index)
        walk(tree_->topLevelItem(index));
    return out;
}

QTreeWidgetItem *StructureView::item_of(const std::string &identity) const {
    for (QTreeWidgetItem *item : all_items()) {
        if (identity_of(item) == identity)
            return item;
    }
    return nullptr;
}

void StructureView::refresh(AppSession &session) {
    if (tree_ == nullptr)
        return;
    TimelineSession *live = session.timeline_session();
    const RowModel model = live == nullptr ? RowModel() : build_row_model(live->scene());
    std::vector<QTreeWidgetItem *> items = all_items();
    bool same = items.size() == model.rows.size();
    for (std::size_t index = 0; same && index < items.size(); ++index)
        same = identity_of(items[index]) == model.rows[index].identity.text();
    const bool previous = updating_;
    updating_ = true;
    if (same) {
        //   同一份行模型（身份与顺序都没变）就只是把这一刻的读数写回那几个格子：一次选择不该把树拆了重搭
        //   （那会把信号里还在用的那一项删掉）。
        for (std::size_t index = 0; index < items.size(); ++index) {
            const Row &row = model.rows[index];
            items[index]->setText(0, QString::fromStdString(row.name));
            items[index]->setText(1, kind_label(row));
            items[index]->setText(2, QString::number(static_cast<qulonglong>(row.key_frames.size())));
        }
        sync_selection(session);
        updating_ = previous;
        return;
    }
    std::vector<std::string> folded;
    for (QTreeWidgetItem *item : items) {
        if (item->childCount() > 0 && !item->isExpanded())
            folded.push_back(identity_of(item));
    }
    tree_->clear();
    QHash<QString, QTreeWidgetItem *> by_identity;
    for (const Row &row : model.rows) {
        const QString identity = QString::fromStdString(row.identity.text());
        QTreeWidgetItem *parent_item =
            row.parent.empty() ? nullptr : by_identity.value(QString::fromStdString(row.parent), nullptr);
        QTreeWidgetItem *item = parent_item != nullptr ? new QTreeWidgetItem(parent_item) : new QTreeWidgetItem(tree_);
        item->setText(0, QString::fromStdString(row.name));
        item->setText(1, kind_label(row));
        item->setText(2, QString::number(static_cast<qulonglong>(row.key_frames.size())));
        item->setData(0, kIdentityRole, identity);
        item->setData(0, kKindRole, QString::fromUtf8(row_kind_name(row.identity.kind)));
        by_identity.insert(identity, item);
    }
    for (QTreeWidgetItem *item : all_items())
        item->setExpanded(true);
    for (const std::string &identity : folded) {
        if (QTreeWidgetItem *item = item_of(identity))
            item->setExpanded(false);
    }
    sync_selection(session);
    updating_ = previous;
}

void StructureView::sync_selection(AppSession &session) {
    if (tree_ == nullptr)
        return;
    const AppState state = session.state();
    std::string wanted;
    if (state.has_model) {
        wanted = state.selected_bone >= 0 ? row_identity_text(RowKind::Bone, state.selected_bone)
                                          : row_identity_text(RowKind::Model, 0);
    }
    QTreeWidgetItem *item = wanted.empty() ? nullptr : item_of(wanted);
    if (item == nullptr) {
        tree_->setCurrentItem(nullptr);
        return;
    }
    //   折叠是窗口私有的状态：刷新不替人展开一个组（选中项落在折起来的组里时它就那么待着）。
    tree_->setCurrentItem(item);
}

StructureView::Activation StructureView::activate(const std::string &identity) {
    QTreeWidgetItem *item = item_of(identity);
    if (item == nullptr)
        return Activation::Unknown;
    const std::string kind = item->data(0, kKindRole).toString().toStdString();
    if (kind == row_kind_name(RowKind::Group)) {
        const bool previous = updating_;
        updating_ = true;
        item->setExpanded(!item->isExpanded());
        updating_ = previous;
        return Activation::Folded;
    }
    if (tree_->currentItem() == item) {
        notify(identity);
        return Activation::Selected;
    }
    for (QTreeWidgetItem *parent = item->parent(); parent != nullptr; parent = parent->parent())
        parent->setExpanded(true);
    tree_->setCurrentItem(item);
    tree_->scrollToItem(item);
    return Activation::Selected;
}

bool StructureView::send_key(int key) {
    if (tree_ == nullptr)
        return false;
    const long long before = tree_->delete_keys_ignored();
    QKeyEvent event(QEvent::KeyPress, key, Qt::NoModifier);
    QCoreApplication::sendEvent(tree_, &event);
    return tree_->delete_keys_ignored() != before;
}

void StructureView::notify(const std::string &identity) {
    if (callback_)
        callback_(identity);
}

StructureView::LiveReading StructureView::live_reading(AppSession &session) {
    LiveReading out;
    if (tree_ == nullptr)
        return out;
    const std::vector<QTreeWidgetItem *> items = all_items();
    out.rows = items.size();
    const auto hidden = [](const QTreeWidgetItem *item) {
        for (const QTreeWidgetItem *parent = item->parent(); parent != nullptr; parent = parent->parent()) {
            if (!parent->isExpanded())
                return true;
        }
        return false;
    };
    for (QTreeWidgetItem *item : items) {
        out.identities.push_back(identity_of(item));
        if (!hidden(item))
            ++out.visible_rows;
        if (item->childCount() > 0 && !item->isExpanded())
            out.folded.push_back(identity_of(item));
    }
    QTreeWidgetItem *current = tree_->currentItem();
    if (current != nullptr) {
        out.has_selection = true;
        out.selected_identity = identity_of(current);
    }
    const AppState state = session.state();
    if (state.has_model) {
        out.session_selected_identity = state.selected_bone >= 0 ? row_identity_text(RowKind::Bone, state.selected_bone)
                                                                 : row_identity_text(RowKind::Model, 0);
    }
    out.selection_matches_the_session = out.has_selection && out.selected_identity == out.session_selected_identity;
    TimelineSession *live = session.timeline_session();
    const RowModel model = live == nullptr ? RowModel() : build_row_model(live->scene());
    out.row_model_rows = model.rows.size();
    out.identities_match_the_row_model = model.rows.size() == out.identities.size();
    for (std::size_t index = 0; out.identities_match_the_row_model && index < model.rows.size(); ++index) {
        if (model.rows[index].identity.text() != out.identities[index])
            out.identities_match_the_row_model = false;
    }
    out.delete_keys_ignored = tree_->delete_keys_ignored();
    return out;
}

namespace {

std::string quote_list(const std::vector<std::string> &values) {
    std::string out = "[";
    for (std::size_t index = 0; index < values.size(); ++index) {
        if (index != 0)
            out += ",";
        out += json::quote(values[index]);
    }
    out += "]";
    return out;
}

}

std::string structure_reading_json(const std::string &surface, const StructureView::LiveReading &reading) {
    return std::string("{") + json::quote("surface") + ":" + json::quote(surface) + "," + json::quote("has_window") +
           ":true," + json::quote("rows") + ":" + json::integer(static_cast<long long>(reading.rows)) + "," +
           json::quote("visible_rows") + ":" + json::integer(static_cast<long long>(reading.visible_rows)) + "," +
           json::quote("identities") + ":" + quote_list(reading.identities) + "," + json::quote("folded") + ":" +
           quote_list(reading.folded) + "," + json::quote("has_selection") + ":" +
           (reading.has_selection ? "true" : "false") + "," + json::quote("selected_identity") + ":" +
           json::quote(reading.selected_identity) + "," + json::quote("session_selected_identity") + ":" +
           json::quote(reading.session_selected_identity) + "," + json::quote("selection_matches_the_session") + ":" +
           (reading.selection_matches_the_session ? "true" : "false") + "," + json::quote("row_model_rows") + ":" +
           json::integer(static_cast<long long>(reading.row_model_rows)) + "," +
           json::quote("identities_match_the_row_model") + ":" +
           (reading.identities_match_the_row_model ? "true" : "false") + "," + json::quote("delete_keys_ignored") +
           ":" + json::integer(reading.delete_keys_ignored) + "}";
}

}
}
