#include "gui/rows_model.h"

#include "gui/language.h"

#include <algorithm>
#include <utility>

namespace mmdm {
namespace gui {
namespace {

const char *kind_key(values::RowClass one) {
    switch (one) {
    case values::RowClass::Model:
        return "structure.kind.model";
    case values::RowClass::DisplayFrame:
        return "structure.kind.display_frame";
    case values::RowClass::SpecialFrame:
        return "structure.kind.special_frame";
    case values::RowClass::Ungrouped:
        return "structure.kind.ungrouped";
    case values::RowClass::MorphCategory:
        return "structure.kind.morph_category";
    case values::RowClass::Controllers:
        return "structure.kind.controllers";
    case values::RowClass::Bone:
        return "structure.kind.bone";
    case values::RowClass::Morph:
        return "structure.kind.morph";
    case values::RowClass::Camera:
        return "structure.kind.camera";
    case values::RowClass::Controller:
        //   A controller is a bone the model does not carry: its row says what a bone's row says, and only the group it
        //   stands under tells a reader that the model has no bone of that name.
        return "structure.kind.bone";
    }
    return "structure.kind.model";
}

const char *morph_category_key(MorphCategory category) {
    switch (category) {
    case MorphCategory::System:
        return "structure.morph_category.system";
    case MorphCategory::Eyebrow:
        return "structure.morph_category.eyebrow";
    case MorphCategory::Eye:
        return "structure.morph_category.eye";
    case MorphCategory::Mouth:
        return "structure.morph_category.mouth";
    case MorphCategory::Other:
        return "structure.morph_category.other";
    case MorphCategory::Unknown:
        break;
    }
    return "structure.kind.morph_category";
}

//   A model's own row stands open and every group under it stands closed: the tree opens on what the session holds, and
//   a group is asked for one press at a time.
bool open_by_default(int level) { return level == 0; }

//   One selected key as one cell of the set of them: which row and which frame.
struct SelectedKeyCells {
    std::size_t operator()(const std::pair<values::RowIdentity, int> &cells) const {
        return values::RowIdentityHash{}(cells.first) * 31u + static_cast<std::size_t>(cells.second);
    }
};

}

RowsModel::RowsModel(QObject *parent) : QAbstractListModel(parent) {}

int RowsModel::rowCount(const QModelIndex &parent) const {
    return parent.isValid() ? 0 : static_cast<int>(cells_.size());
}

QVariant RowsModel::data(const QModelIndex &index, int role) const {
    if (!index.isValid() || index.row() < 0 || index.row() >= static_cast<int>(cells_.size()))
        return QVariant();
    const Cell &cell = cells_[static_cast<std::size_t>(index.row())];
    switch (role) {
    case IdentityRole:
        //   The one edge where a row names itself as text: QML only ever calls a row by this.
        return QString::fromStdString(cell.identity.text());
    case NameRole:
        return QString::fromStdString(cell.name);
    case KindTextRole:
        return QString::fromStdString(cell.kind_text);
    case IndentRole:
        return cell.indent;
    case ExpandedRole:
        return cell.expanded;
    case MarkedRole:
        return cell.marked;
    case MainRole:
        return cell.main;
    case HasChildrenRole:
        return cell.has_children;
    case KeyFramesRole: {
        QVariantList frames;
        for (const int frame : cell.key_frames)
            frames.push_back(frame);
        return frames;
    }
    case SelectedKeyFramesRole: {
        QVariantList frames;
        for (const int frame : cell.selected_key_frames)
            frames.push_back(frame);
        return frames;
    }
    case AggregateRole:
        return cell.aggregate;
    case MainKeyFrameRole:
        return cell.main_key_frame;
    default:
        return QVariant();
    }
}

QHash<int, QByteArray> RowsModel::roleNames() const {
    return {{IdentityRole, "identity"},   {NameRole, "name"},
            {KindTextRole, "kindText"},   {IndentRole, "indent"},
            {ExpandedRole, "expanded"},   {MarkedRole, "marked"},
            {MainRole, "main"},           {HasChildrenRole, "hasChildren"},
            {KeyFramesRole, "keyFrames"}, {SelectedKeyFramesRole, "selectedKeyFrames"},
            {AggregateRole, "aggregate"}, {MainKeyFrameRole, "mainKeyFrame"}};
}

void RowsModel::show_rows(const values::RowModel &rows, const std::vector<values::RowIdentity> &marked,
                          const std::optional<values::RowIdentity> &main, const session::KeySelection &keys) {
    std::unordered_set<std::pair<values::RowIdentity, int>, SelectedKeyCells> held;
    keys.keys.for_each([&](const session::SelectedKey &key) { held.insert({key.row, static_cast<int>(key.frame)}); });
    const session::SelectedKey main_key = keys.main();
    const bool a_main_key_stands = keys.present() && keys.holds(main_key);
    std::unordered_set<values::RowIdentity, values::RowIdentityHash> marked_set(marked.begin(), marked.end());
    std::vector<Cell> next;
    next.reserve(rows.rows.size());
    for (const values::Row &row : rows.rows) {
        Cell cell;
        cell.identity = row.identity;
        cell.parent = row.parent;
        cell.kind = values::row_class_of(row);
        cell.category = cell.kind == values::RowClass::MorphCategory ? static_cast<MorphCategory>(row.identity.index)
                                                                     : MorphCategory::Unknown;
        cell.name = cell.category == MorphCategory::Unknown
                        ? row.name
                        : mmdm::gui::tr(morph_category_key(cell.category)).toStdString();
        cell.kind_text = mmdm::gui::tr(kind_key(cell.kind)).toStdString();
        cell.indent = row.level;
        cell.expanded =
            flipped_.count(cell.identity) != 0 ? !open_by_default(cell.indent) : open_by_default(cell.indent);
        cell.aggregate = values::row_is_aggregate(row);
        cell.marked = marked_set.count(cell.identity) != 0;
        cell.main = main && *main == cell.identity;
        cell.main_key_frame =
            a_main_key_stands && cell.identity == main_key.row ? static_cast<int>(main_key.frame) : -1;
        for (const FrameIndex frame : row.key_frames) {
            cell.key_frames.push_back(static_cast<int>(frame));
            if (held.count({cell.identity, static_cast<int>(frame)}) != 0)
                cell.selected_key_frames.push_back(static_cast<int>(frame));
        }
        next.push_back(std::move(cell));
    }
    std::unordered_set<values::RowIdentity, values::RowIdentityHash> parents;
    for (const Cell &cell : next) {
        if (cell.parent)
            parents.insert(*cell.parent);
    }
    for (Cell &cell : next)
        cell.has_children = parents.count(cell.identity) != 0;

    const bool same_rows = next.size() == cells_.size() &&
                           std::equal(next.begin(), next.end(), cells_.begin(),
                                      [](const Cell &a, const Cell &b) { return a.identity == b.identity; });
    if (!same_rows) {
        beginResetModel();
        cells_ = std::move(next);
        rebuild_index();
        ++rebuilds_;
        endResetModel();
        emit changed();
        return;
    }

    for (std::size_t at = 0; at < next.size(); ++at) {
        const Cell &was = cells_[at];
        const Cell &now = next[at];
        QList<int> moved;
        if (now.name != was.name)
            moved.push_back(NameRole);
        if (now.kind_text != was.kind_text)
            moved.push_back(KindTextRole);
        if (now.indent != was.indent)
            moved.push_back(IndentRole);
        if (now.expanded != was.expanded)
            moved.push_back(ExpandedRole);
        if (now.marked != was.marked)
            moved.push_back(MarkedRole);
        if (now.main != was.main)
            moved.push_back(MainRole);
        if (now.has_children != was.has_children)
            moved.push_back(HasChildrenRole);
        if (now.aggregate != was.aggregate)
            moved.push_back(AggregateRole);
        if (now.key_frames != was.key_frames)
            moved.push_back(KeyFramesRole);
        if (now.selected_key_frames != was.selected_key_frames)
            moved.push_back(SelectedKeyFramesRole);
        if (now.main_key_frame != was.main_key_frame)
            moved.push_back(MainKeyFrameRole);
        cells_[at] = now;
        if (!moved.isEmpty()) {
            const QModelIndex at_row = index(static_cast<int>(at), 0);
            emit dataChanged(at_row, at_row, moved);
        }
    }
    emit changed();
}

void RowsModel::rebuild_index() {
    at_row_.clear();
    at_row_.reserve(cells_.size());
    for (std::size_t at = 0; at < cells_.size(); ++at)
        at_row_.emplace(cells_[at].identity, static_cast<int>(at));
}

void RowsModel::retranslate() {
    for (std::size_t at = 0; at < cells_.size(); ++at) {
        Cell &cell = cells_[at];
        QList<int> moved;
        const std::string kind_text = mmdm::gui::tr(kind_key(cell.kind)).toStdString();
        if (kind_text != cell.kind_text) {
            cell.kind_text = kind_text;
            moved.push_back(KindTextRole);
        }
        if (cell.category != MorphCategory::Unknown) {
            const std::string name = mmdm::gui::tr(morph_category_key(cell.category)).toStdString();
            if (name != cell.name) {
                cell.name = name;
                moved.push_back(NameRole);
            }
        }
        if (moved.isEmpty())
            continue;
        const QModelIndex at_row = index(static_cast<int>(at), 0);
        emit dataChanged(at_row, at_row, moved);
    }
}

const values::RowIdentity &RowsModel::identity_of(int row) const {
    static const values::RowIdentity none;
    if (row < 0 || row >= static_cast<int>(cells_.size()))
        return none;
    return cells_[static_cast<std::size_t>(row)].identity;
}

const std::optional<values::RowIdentity> &RowsModel::parent_of(int row) const {
    static const std::optional<values::RowIdentity> none;
    if (row < 0 || row >= static_cast<int>(cells_.size()))
        return none;
    return cells_[static_cast<std::size_t>(row)].parent;
}

int RowsModel::row_of(const values::RowIdentity &identity) const {
    const auto found = at_row_.find(identity);
    return found == at_row_.end() ? -1 : found->second;
}

const std::vector<int> &RowsModel::key_frames_of(int row) const {
    static const std::vector<int> empty;
    if (row < 0 || row >= static_cast<int>(cells_.size()))
        return empty;
    return cells_[static_cast<std::size_t>(row)].key_frames;
}

int RowsModel::main_key_frame_of(int row) const {
    if (row < 0 || row >= static_cast<int>(cells_.size()))
        return -1;
    return cells_[static_cast<std::size_t>(row)].main_key_frame;
}

bool RowsModel::row_is_aggregate(int row) const {
    return row >= 0 && row < static_cast<int>(cells_.size()) && cells_[static_cast<std::size_t>(row)].aggregate;
}

bool RowsModel::row_is_marked(int row) const {
    return row >= 0 && row < static_cast<int>(cells_.size()) && cells_[static_cast<std::size_t>(row)].marked;
}

bool RowsModel::row_is_main(int row) const {
    return row >= 0 && row < static_cast<int>(cells_.size()) && cells_[static_cast<std::size_t>(row)].main;
}

bool RowsModel::row_is_expanded(int row) const {
    return row < 0 || row >= static_cast<int>(cells_.size()) || cells_[static_cast<std::size_t>(row)].expanded;
}

void RowsModel::set_expanded(const values::RowIdentity &identity, bool on) {
    for (std::size_t at = 0; at < cells_.size(); ++at) {
        Cell &cell = cells_[at];
        if (cell.identity != identity)
            continue;
        if (cell.expanded == on)
            return;
        if (on == open_by_default(cell.indent))
            flipped_.erase(identity);
        else
            flipped_.insert(identity);
        cell.expanded = on;
        const QModelIndex at_row = index(static_cast<int>(at), 0);
        emit dataChanged(at_row, at_row, {ExpandedRole});
        return;
    }
}

}
}
