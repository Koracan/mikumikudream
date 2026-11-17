#pragma once

#include "core/merkle.h"
#include "core/persistent_vector.h"

#include <algorithm>
#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <utility>
#include <vector>

namespace mmdm {

constexpr std::size_t kKeyMapBranching = 32;
constexpr std::size_t kKeyMapShift = 5;

//   The three records a frame reads out of one track, each the first record of its frame in canonical order: the
//   last frame at or before it, the first frame after it, and the track's first frame. A side that has no record is
//   null. This is the read a sampler makes every frame, so the map answers it without materialising the track.
template <class T> struct KeyNeighbourhoodOf {
    const T *at_or_before = nullptr;
    const T *after = nullptr;
    const T *first = nullptr;
};

//   An immutable map from a frame to the records that frame carries, structurally shared and sparse: an absent
//   subtree is a null pointer and no element stands in for it. A frame carries one record in the common case and
//   several only when a file repeated the frame; the first of them is held inline and the rest behind a shared
//   list, so the common path costs what a single record costs. The frame is the path, so the same records are the
//   same value however they were reached, and deleting a frame moves no element. The element type carries its
//   frame in a member named frame.
template <class T, class Bytes = VectorElementBytes<T>> class PersistentKeyMap {
  public:
    PersistentKeyMap() = default;

    //   The canonical order: the caller says which of two records at one frame comes first, so the records of a
    //   frame are the same however the input was ordered. Every record the input carries goes in, none is dropped.
    template <class Before> static PersistentKeyMap from_a_sequence(std::vector<T> values, Before before);

    std::size_t size() const { return size_; }
    bool empty() const { return size_ == 0; }
    const Identity &identity() const;

    //   The first record of that frame in canonical order; null means this frame carries nothing.
    const T *find(FrameIndex frame) const;
    //   How many records that frame carries: 0, 1, or more when a file repeated the frame.
    std::size_t count_at(FrameIndex frame) const;

    //   The records a frame sits between, read straight off the frame path: at most one level of branching work per
    //   level the map built, never a walk over the keys. A frame before the track's first has no record at or
    //   before it.
    KeyNeighbourhoodOf<T> neighbourhood_of(FrameIndex frame) const;

    //   The first frame this map carries, found by walking the leftmost non-empty subtree, never a walk over the
    //   keys. A map with no key answers with nothing, not with a frame that could be one.
    std::optional<FrameIndex> the_first_frame() const;
    //   The last frame it carries: a cell this map keeps beside its size, moved by the one write and the one erase
    //   below, so a reader answers without walking the track at all.
    std::optional<FrameIndex> the_last_frame() const { return last_frame_; }

    //   One write puts one record at that frame: whatever the frame carried becomes this record.
    PersistentKeyMap set(FrameIndex frame, const T &value) const;
    //   One erase takes whatever that frame carries; removed says how many records went.
    PersistentKeyMap erase(FrameIndex frame, std::size_t *removed = nullptr) const;

    //   Ascending frame order, and the records of one frame in canonical order.
    template <class Fn> void for_each(Fn &&fn) const;
    //   Every record that frame carries, in canonical order; nothing when the frame carries nothing.
    template <class Fn> void records_at(FrameIndex frame, Fn &&fn) const;
    std::vector<T> to_a_sequence() const;

  private:
    //   One frame's records: the first inline, the rest behind a list only a repeated frame ever fills.
    struct Group {
        T first;
        std::shared_ptr<const std::vector<T>> rest;
    };
    struct Node {
        virtual ~Node() = default;
        Identity identity;
        bool leaf = false;
    };
    struct Leaf : Node {
        Leaf() { this->leaf = true; }
        std::array<Group, kKeyMapBranching> groups;
        std::uint32_t present = 0;
    };
    struct Inner : Node {
        std::array<std::shared_ptr<const Node>, kKeyMapBranching> children;
    };

    PersistentKeyMap(std::shared_ptr<const Node> root, std::size_t height, std::size_t size,
                     std::optional<FrameIndex> last_frame)
        : root_(std::move(root)), height_(height), size_(size), last_frame_(last_frame) {}

    //   The level a frame needs is the highest five-bit digit of its own number: frame zero needs none, and no frame
    //   reaches past level six, because a frame is thirty-two bits.
    static std::size_t the_level_of(FrameIndex frame) {
        const std::uint32_t bits = static_cast<std::uint32_t>(frame);
        return bits == 0 ? 0 : (static_cast<std::size_t>(std::bit_width(bits)) - 1) / kKeyMapShift;
    }
    //   The records one write puts at a frame: the caller's own run, so a single record costs no allocation.
    struct Records {
        const T *items = nullptr;
        std::size_t count = 0;

        const T &front() const { return *items; }
    };
    //   A frame that needs a level this map does not build is not in it, and every frame it does hold sorts below
    //   that one: the leaf under the last level cannot tell the windows apart on its own.
    bool reaches_the_level_of(FrameIndex frame) const { return the_level_of(frame) <= height_; }
    //   What the cell holds after one write: this frame when it is past the last one, the old answer otherwise. Past
    //   is the frame's own path order, not its sign, so a frame the path sorts high counts even when it is negative:
    //   the cell has to answer what a walk down the rightmost subtree answers.
    static std::optional<FrameIndex> the_last_after_writing(const std::optional<FrameIndex> &last, FrameIndex frame) {
        return !last.has_value() || static_cast<std::uint32_t>(frame) > static_cast<std::uint32_t>(*last)
                   ? std::optional<FrameIndex>(frame)
                   : last;
    }
    static std::size_t slot_of(FrameIndex frame, std::size_t level) {
        return (static_cast<std::uint32_t>(frame) >> (kKeyMapShift * level)) & (kKeyMapBranching - 1);
    }
    static std::size_t group_size(const Group &group) { return 1 + (group.rest == nullptr ? 0 : group.rest->size()); }
    static Identity leaf_identity(const Leaf &leaf);
    static Identity inner_identity(const Inner &inner);
    static std::shared_ptr<const Node> a_leaf(FrameIndex frame, Records records);
    static const T *find_in(const std::shared_ptr<const Node> &node, std::size_t level, FrameIndex frame);
    static const Node *the_node_at(const std::shared_ptr<const Node> &node, std::size_t level, FrameIndex frame);
    static std::size_t count_in(const std::shared_ptr<const Node> &node, std::size_t level, FrameIndex frame);
    static const T *at_or_before_in(const std::shared_ptr<const Node> &node, std::size_t level, FrameIndex frame);
    static const T *after_in(const std::shared_ptr<const Node> &node, std::size_t level, FrameIndex frame);
    static const T *the_first_in(const std::shared_ptr<const Node> &node, std::size_t level);
    static const T *the_last_in(const std::shared_ptr<const Node> &node, std::size_t level);
    static std::shared_ptr<const Node> set_in(const std::shared_ptr<const Node> &node, std::size_t level,
                                              FrameIndex frame, Records records, std::ptrdiff_t *delta);
    static std::shared_ptr<const Node> erase_in(const std::shared_ptr<const Node> &node, std::size_t level,
                                                FrameIndex frame, std::size_t *removed);
    static void walk(const std::shared_ptr<const Node> &node, std::size_t level, std::vector<T> *out);
    PersistentKeyMap with_records(FrameIndex frame, Records records) const;

    std::shared_ptr<const Node> root_;
    //   The level the root stands at: the one the highest frame of this map needs, and no level above it. Nothing
    //   below depends on it (a path is read at the absolute level of each digit), so it is a function of what the
    //   map holds, and two maps with the same frames are built the same shape.
    std::size_t height_ = 0;
    std::size_t size_ = 0;
    std::optional<FrameIndex> last_frame_;
};

template <class T, class Bytes> const Identity &PersistentKeyMap<T, Bytes>::identity() const {
    static const Identity empty = merkle_identity("persistent-key-map.empty", nullptr, 0, std::string());
    return root_ == nullptr ? empty : root_->identity;
}

template <class T, class Bytes> Identity PersistentKeyMap<T, Bytes>::leaf_identity(const Leaf &leaf) {
    CanonicalBytes payload;
    payload.u64(leaf.present);
    for (std::size_t slot = 0; slot < kKeyMapBranching; slot++) {
        if ((leaf.present & (1u << slot)) == 0)
            continue;
        const Group &group = leaf.groups[slot];
        payload.size(group_size(group));
        const std::size_t first_at = payload.open_a_run();
        Bytes::write(payload, group.first);
        payload.close_the_run(first_at);
        if (group.rest == nullptr)
            continue;
        for (const T &record : *group.rest) {
            const std::size_t at = payload.open_a_run();
            Bytes::write(payload, record);
            payload.close_the_run(at);
        }
    }
    return merkle_identity("persistent-key-map.leaf", nullptr, 0, payload.value());
}

//   Only the groups a node holds are hashed, plus the mask that says which groups those are: an absent slot costs
//   nothing here, and the mask keeps two shapes with the same children in different groups from reading alike.
template <class T, class Bytes> Identity PersistentKeyMap<T, Bytes>::inner_identity(const Inner &inner) {
    std::array<Identity, kKeyMapBranching> children;
    std::uint64_t present = 0;
    std::size_t held = 0;
    for (std::size_t slot = 0; slot < kKeyMapBranching; slot++) {
        if (inner.children[slot] == nullptr)
            continue;
        present |= std::uint64_t{1} << slot;
        children[held++] = inner.children[slot]->identity;
    }
    //   A node holding one child answers with that child's identity. The level a subtree hangs at is the level its
    //   own frames put it at, so the chain above it says nothing the frames do not, and leaving the chain out is
    //   what keeps one set of keys one identity whether it grew or shrank its way to that height.
    if (held == 1)
        return children[0];
    CanonicalBytes payload;
    payload.u64(present);
    return merkle_identity("persistent-key-map.node", children.data(), held, payload.value());
}

template <class T, class Bytes>
std::shared_ptr<const typename PersistentKeyMap<T, Bytes>::Node> PersistentKeyMap<T, Bytes>::a_leaf(FrameIndex frame,
                                                                                                    Records records) {
    auto leaf = std::make_shared<Leaf>();
    const std::size_t slot = slot_of(frame, 0);
    leaf->groups[slot].first = records.front();
    if (records.count > 1)
        leaf->groups[slot].rest =
            std::make_shared<const std::vector<T>>(records.items + 1, records.items + records.count);
    leaf->present = 1u << slot;
    leaf->identity = leaf_identity(*leaf);
    return leaf;
}

template <class T, class Bytes>
const T *PersistentKeyMap<T, Bytes>::find_in(const std::shared_ptr<const Node> &node, std::size_t level,
                                             FrameIndex frame) {
    if (node == nullptr)
        return nullptr;
    if (level == 0) {
        const auto &leaf = static_cast<const Leaf &>(*node);
        const std::size_t slot = slot_of(frame, 0);
        return (leaf.present & (1u << slot)) != 0 ? &leaf.groups[slot].first : nullptr;
    }
    return find_in(static_cast<const Inner &>(*node).children[slot_of(frame, level)], level - 1, frame);
}

template <class T, class Bytes>
const typename PersistentKeyMap<T, Bytes>::Node *
PersistentKeyMap<T, Bytes>::the_node_at(const std::shared_ptr<const Node> &node, std::size_t level, FrameIndex frame) {
    if (node == nullptr)
        return nullptr;
    if (level == 0)
        return node.get();
    return the_node_at(static_cast<const Inner &>(*node).children[slot_of(frame, level)], level - 1, frame);
}

template <class T, class Bytes>
std::size_t PersistentKeyMap<T, Bytes>::count_in(const std::shared_ptr<const Node> &node, std::size_t level,
                                                 FrameIndex frame) {
    if (node == nullptr)
        return 0;
    if (level == 0) {
        const auto &leaf = static_cast<const Leaf &>(*node);
        const std::size_t slot = slot_of(frame, 0);
        return (leaf.present & (1u << slot)) == 0 ? 0 : group_size(leaf.groups[slot]);
    }
    return count_in(static_cast<const Inner &>(*node).children[slot_of(frame, level)], level - 1, frame);
}

template <class T, class Bytes>
std::shared_ptr<const typename PersistentKeyMap<T, Bytes>::Node>
PersistentKeyMap<T, Bytes>::set_in(const std::shared_ptr<const Node> &node, std::size_t level, FrameIndex frame,
                                   Records records, std::ptrdiff_t *delta) {
    if (level == 0) {
        if (node == nullptr) {
            *delta = static_cast<std::ptrdiff_t>(records.count);
            return a_leaf(frame, records);
        }
        const std::size_t slot = slot_of(frame, 0);
        auto leaf = std::make_shared<Leaf>(static_cast<const Leaf &>(*node));
        Group &group = leaf->groups[slot];
        *delta = static_cast<std::ptrdiff_t>(records.count);
        if ((leaf->present & (1u << slot)) != 0) {
            *delta -= static_cast<std::ptrdiff_t>(group_size(group));
        } else {
            leaf->present |= 1u << slot;
        }
        group.first = records.front();
        group.rest = records.count > 1
                         ? std::make_shared<const std::vector<T>>(records.items + 1, records.items + records.count)
                         : nullptr;
        leaf->identity = leaf_identity(*leaf);
        return leaf;
    }
    const std::size_t slot = slot_of(frame, level);
    auto inner =
        node == nullptr ? std::make_shared<Inner>() : std::make_shared<Inner>(static_cast<const Inner &>(*node));
    inner->children[slot] = set_in(inner->children[slot], level - 1, frame, records, delta);
    inner->identity = inner_identity(*inner);
    return inner;
}

template <class T, class Bytes>
std::shared_ptr<const typename PersistentKeyMap<T, Bytes>::Node>
PersistentKeyMap<T, Bytes>::erase_in(const std::shared_ptr<const Node> &node, std::size_t level, FrameIndex frame,
                                     std::size_t *removed) {
    if (node == nullptr)
        return nullptr;
    if (level == 0) {
        const std::size_t slot = slot_of(frame, 0);
        const auto &leaf = static_cast<const Leaf &>(*node);
        if ((leaf.present & (1u << slot)) == 0)
            return node;
        *removed = group_size(leaf.groups[slot]);
        auto next = std::make_shared<Leaf>(leaf);
        next->present &= ~(1u << slot);
        next->groups[slot].first = T();
        next->groups[slot].rest.reset();
        if (next->present == 0)
            return nullptr;
        next->identity = leaf_identity(*next);
        return next;
    }
    const std::size_t slot = slot_of(frame, level);
    const auto &inner = static_cast<const Inner &>(*node);
    std::shared_ptr<const Node> child = erase_in(inner.children[slot], level - 1, frame, removed);
    if (*removed == 0)
        return node;
    auto next = std::make_shared<Inner>(inner);
    next->children[slot] = std::move(child);
    bool any = false;
    for (std::size_t i = 0; i < kKeyMapBranching; i++) {
        if (next->children[i] != nullptr)
            any = true;
    }
    if (!any)
        return nullptr;
    next->identity = inner_identity(*next);
    return next;
}

template <class T, class Bytes> const T *PersistentKeyMap<T, Bytes>::find(FrameIndex frame) const {
    return reaches_the_level_of(frame) ? find_in(root_, height_, frame) : nullptr;
}

template <class T, class Bytes> std::size_t PersistentKeyMap<T, Bytes>::count_at(FrameIndex frame) const {
    return reaches_the_level_of(frame) ? count_in(root_, height_, frame) : 0;
}

template <class T, class Bytes>
const T *PersistentKeyMap<T, Bytes>::the_first_in(const std::shared_ptr<const Node> &node, std::size_t level) {
    if (node == nullptr)
        return nullptr;
    if (level == 0) {
        const auto &leaf = static_cast<const Leaf &>(*node);
        for (std::size_t slot = 0; slot < kKeyMapBranching; slot++) {
            if ((leaf.present & (1u << slot)) != 0)
                return &leaf.groups[slot].first;
        }
        return nullptr;
    }
    const auto &inner = static_cast<const Inner &>(*node);
    for (std::size_t slot = 0; slot < kKeyMapBranching; slot++) {
        if (const T *found = the_first_in(inner.children[slot], level - 1))
            return found;
    }
    return nullptr;
}

template <class T, class Bytes>
const T *PersistentKeyMap<T, Bytes>::the_last_in(const std::shared_ptr<const Node> &node, std::size_t level) {
    if (node == nullptr)
        return nullptr;
    if (level == 0) {
        const auto &leaf = static_cast<const Leaf &>(*node);
        for (std::size_t slot = kKeyMapBranching; slot-- > 0;) {
            if ((leaf.present & (1u << slot)) != 0)
                return &leaf.groups[slot].first;
        }
        return nullptr;
    }
    const auto &inner = static_cast<const Inner &>(*node);
    for (std::size_t slot = kKeyMapBranching; slot-- > 0;) {
        if (const T *found = the_last_in(inner.children[slot], level - 1))
            return found;
    }
    return nullptr;
}

template <class T, class Bytes>
const T *PersistentKeyMap<T, Bytes>::at_or_before_in(const std::shared_ptr<const Node> &node, std::size_t level,
                                                     FrameIndex frame) {
    if (node == nullptr)
        return nullptr;
    const std::size_t slot = slot_of(frame, level);
    if (level == 0) {
        const auto &leaf = static_cast<const Leaf &>(*node);
        for (std::size_t at = slot + 1; at-- > 0;) {
            if ((leaf.present & (1u << at)) != 0)
                return &leaf.groups[at].first;
        }
        return nullptr;
    }
    const auto &inner = static_cast<const Inner &>(*node);
    if (const T *found = at_or_before_in(inner.children[slot], level - 1, frame))
        return found;
    for (std::size_t at = slot; at-- > 0;) {
        if (const T *found = the_last_in(inner.children[at], level - 1))
            return found;
    }
    return nullptr;
}

template <class T, class Bytes>
const T *PersistentKeyMap<T, Bytes>::after_in(const std::shared_ptr<const Node> &node, std::size_t level,
                                              FrameIndex frame) {
    if (node == nullptr)
        return nullptr;
    const std::size_t slot = slot_of(frame, level);
    if (level == 0) {
        const auto &leaf = static_cast<const Leaf &>(*node);
        for (std::size_t at = slot + 1; at < kKeyMapBranching; at++) {
            if ((leaf.present & (1u << at)) != 0)
                return &leaf.groups[at].first;
        }
        return nullptr;
    }
    const auto &inner = static_cast<const Inner &>(*node);
    if (const T *found = after_in(inner.children[slot], level - 1, frame))
        return found;
    for (std::size_t at = slot + 1; at < kKeyMapBranching; at++) {
        if (const T *found = the_first_in(inner.children[at], level - 1))
            return found;
    }
    return nullptr;
}

template <class T, class Bytes> std::optional<FrameIndex> PersistentKeyMap<T, Bytes>::the_first_frame() const {
    const T *first = the_first_in(root_, height_);
    return first == nullptr ? std::nullopt : std::optional<FrameIndex>(first->frame);
}

template <class T, class Bytes>
KeyNeighbourhoodOf<T> PersistentKeyMap<T, Bytes>::neighbourhood_of(FrameIndex frame) const {
    KeyNeighbourhoodOf<T> out;
    out.first = the_first_in(root_, height_);
    if (frame < 0) {
        out.after = out.first;
        return out;
    }
    if (!reaches_the_level_of(frame)) {
        out.at_or_before = the_last_in(root_, height_);
        return out;
    }
    out.at_or_before = at_or_before_in(root_, height_, frame);
    out.after = after_in(root_, height_, frame);
    return out;
}

template <class T, class Bytes>
PersistentKeyMap<T, Bytes> PersistentKeyMap<T, Bytes>::with_records(FrameIndex frame, Records records) const {
    std::shared_ptr<const Node> root = root_;
    std::size_t height = height_;
    const std::size_t needed = the_level_of(frame);
    if (root == nullptr) {
        height = needed;
    } else {
        //   Every frame this map already holds is below the level the new one needs, so they all hang at slot zero of
        //   every level above its own: growing hands the old root to that slot instead of walking it again.
        while (height < needed) {
            auto inner = std::make_shared<Inner>();
            inner->children[0] = std::move(root);
            inner->identity = inner_identity(*inner);
            root = std::move(inner);
            height++;
        }
    }
    std::ptrdiff_t delta = 0;
    root = set_in(root, height, frame, records, &delta);
    return PersistentKeyMap(std::move(root), height,
                            static_cast<std::size_t>(static_cast<std::ptrdiff_t>(size_) + delta),
                            the_last_after_writing(last_frame_, frame));
}

template <class T, class Bytes>
PersistentKeyMap<T, Bytes> PersistentKeyMap<T, Bytes>::set(FrameIndex frame, const T &value) const {
    const T one[1] = {value};
    return with_records(frame, Records{one, 1});
}

template <class T, class Bytes>
PersistentKeyMap<T, Bytes> PersistentKeyMap<T, Bytes>::erase(FrameIndex frame, std::size_t *removed) const {
    if (removed != nullptr)
        *removed = 0;
    if (!reaches_the_level_of(frame))
        return *this;
    std::size_t gone = 0;
    std::shared_ptr<const Node> root = erase_in(root_, height_, frame, &gone);
    if (removed != nullptr)
        *removed = gone;
    if (gone == 0)
        return *this;
    std::optional<FrameIndex> last_frame = last_frame_;
    if (last_frame.has_value() && *last_frame == frame) {
        const T *last = the_last_in(root, height_);
        last_frame = last == nullptr ? std::nullopt : std::optional<FrameIndex>(last->frame);
    }
    std::size_t height = last_frame.has_value() ? the_level_of(*last_frame) : 0;
    //   The levels the last frame no longer reaches hold one child at slot zero and nothing else, and that child
    //   already carries the identity this map reads at the top, so dropping them is a move, not a re-hash.
    for (std::size_t level = height_; root != nullptr && level > height; level--)
        root = static_cast<const Inner &>(*root).children[0];
    return PersistentKeyMap(std::move(root), height, size_ - gone, last_frame);
}

template <class T, class Bytes>
void PersistentKeyMap<T, Bytes>::walk(const std::shared_ptr<const Node> &node, std::size_t level, std::vector<T> *out) {
    if (node == nullptr)
        return;
    if (level == 0) {
        const auto &leaf = static_cast<const Leaf &>(*node);
        for (std::size_t slot = 0; slot < kKeyMapBranching; slot++) {
            if ((leaf.present & (1u << slot)) == 0)
                continue;
            const Group &group = leaf.groups[slot];
            out->push_back(group.first);
            if (group.rest != nullptr) {
                for (const T &record : *group.rest)
                    out->push_back(record);
            }
        }
        return;
    }
    const auto &inner = static_cast<const Inner &>(*node);
    for (std::size_t slot = 0; slot < kKeyMapBranching; slot++)
        walk(inner.children[slot], level - 1, out);
}

template <class T, class Bytes> std::vector<T> PersistentKeyMap<T, Bytes>::to_a_sequence() const {
    std::vector<T> out;
    out.reserve(size_);
    walk(root_, height_, &out);
    return out;
}

template <class T, class Bytes>
template <class Fn>
void PersistentKeyMap<T, Bytes>::records_at(FrameIndex frame, Fn &&fn) const {
    const Node *node = reaches_the_level_of(frame) ? the_node_at(root_, height_, frame) : nullptr;
    if (node == nullptr)
        return;
    const auto &leaf = static_cast<const Leaf &>(*node);
    const std::size_t slot = slot_of(frame, 0);
    if ((leaf.present & (1u << slot)) == 0)
        return;
    const Group &group = leaf.groups[slot];
    fn(group.first);
    if (group.rest != nullptr) {
        for (const T &record : *group.rest)
            fn(record);
    }
}

template <class T, class Bytes> template <class Fn> void PersistentKeyMap<T, Bytes>::for_each(Fn &&fn) const {
    struct Visit {
        static void go(const std::shared_ptr<const Node> &node, std::size_t level, Fn &visit) {
            if (node == nullptr)
                return;
            if (level == 0) {
                const auto &leaf = static_cast<const Leaf &>(*node);
                for (std::size_t slot = 0; slot < kKeyMapBranching; slot++) {
                    if ((leaf.present & (1u << slot)) == 0)
                        continue;
                    const Group &group = leaf.groups[slot];
                    visit(group.first);
                    if (group.rest != nullptr) {
                        for (const T &record : *group.rest)
                            visit(record);
                    }
                }
                return;
            }
            const auto &inner = static_cast<const Inner &>(*node);
            for (std::size_t slot = 0; slot < kKeyMapBranching; slot++)
                go(inner.children[slot], level - 1, visit);
        }
    };
    Visit::go(root_, height_, fn);
}

template <class T, class Bytes>
template <class Before>
PersistentKeyMap<T, Bytes> PersistentKeyMap<T, Bytes>::from_a_sequence(std::vector<T> values, Before before) {
    std::stable_sort(values.begin(), values.end(), before);
    PersistentKeyMap map;
    std::size_t at = 0;
    while (at < values.size()) {
        std::size_t end = at;
        while (end < values.size() && values[end].frame == values[at].frame)
            end++;
        map = map.with_records(values[at].frame, Records{values.data() + at, end - at});
        at = end;
    }
    return map;
}

}
