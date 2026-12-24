#pragma once

import mmdm.types;
#include "core/merkle.h"
#include "core/persistent_vector.h"

#include <algorithm>
#include <array>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <optional>
#include <span>
#include <utility>
#include <vector>

namespace mmdm {

//   A node's slots, and the bits of a frame one level reads: the shift is the branching's own logarithm, so the two
//   cannot say different things.
constexpr std::size_t kKeyMapBranching = 32;
constexpr std::size_t kKeyMapShift = std::bit_width(kKeyMapBranching) - 1;
static_assert(std::has_single_bit(kKeyMapBranching),
              "a level's digit is a run of the frame's bits, so the branching is a"
              " power of two");

//   The two records a track puts around a frame: the last at or before it in path order, and the first one after it.
//   A frame before every record the track carries has no at_or_before and reads the track's first record out of after;
//   a record at the frame itself is that frame's at_or_before. This is the read a sampler makes every frame, so the
//   map answers it without materialising the track.
template <class T> struct KeyNeighbourhoodOf {
    const T *at_or_before = nullptr;
    const T *after = nullptr;
};

//   An immutable map from a frame to the records that frame carries, structurally shared and sparse: an absent
//   subtree is a null pointer and no element stands in for it. A frame carries one record in the common case and
//   several only when a file repeated the frame; the first of them is held inline and the rest behind a shared
//   list, so the common path costs what a single record costs. The frame is the path, so the same records are the
//   same value however they were reached, and deleting a frame moves no element. The element type carries its
//   frame in a member named frame, and that member is the key: a write names no frame of its own and a stored frame
//   is never negative, so a query at a negative frame sits before every record. The pointers a read hands out point
//   into nodes this map keeps alive, so they live as long as this map or one sharing its nodes.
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
    //   level the map built, never a walk over the keys.
    KeyNeighbourhoodOf<T> neighbourhood_of(FrameIndex frame) const;

    //   The first frame this map carries, found by walking the leftmost non-empty subtree, never a walk over the
    //   keys. A map with no key answers with nothing, not with a frame that could be one.
    std::optional<FrameIndex> first_frame() const;
    //   The last frame it carries: a cell this map keeps beside its size, moved by the one write and the one erase
    //   below, so a reader answers without walking the track at all.
    std::optional<FrameIndex> last_frame() const { return last_frame_; }

    //   One write puts one record at the frame it carries: whatever that frame carried becomes this record.
    PersistentKeyMap set(const T &value) const;
    //   One erase takes whatever that frame carries; removed says how many records went.
    PersistentKeyMap erase(FrameIndex frame, std::size_t *removed = nullptr) const;
    //   A run of frames gone in one write: the value the same erases would leave, at the smaller of the two prices -
    //   one leaf and its path rebuilt per frame, or every record this map keeps copied and hashed once. The run may come
    //   in any order and may repeat, and a frame the map does not carry takes nothing away.
    PersistentKeyMap erase_all(std::vector<FrameIndex> frames) const;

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
    //   The run of records one frame carries, as the caller holds them while the map is built.
    using Records = std::span<const T>;
    using Slots = std::uint32_t;
    static_assert(kKeyMapBranching <= sizeof(Slots) * 8, "a leaf's slots are held in one word");

    struct Node {
        virtual ~Node() = default;
        Identity identity;
    };
    //   A leaf keeps the groups it holds and nothing else, in slot order, so one write copies what the leaf carries
    //   rather than all thirty-two slots: index_in turns a slot into its place in that run.
    struct Leaf : Node {
        std::vector<Group> groups;
        Slots present = 0;
    };
    struct Inner : Node {
        std::array<std::shared_ptr<const Node>, kKeyMapBranching> children;
    };

    PersistentKeyMap(std::shared_ptr<const Node> root, std::size_t size, std::optional<FrameIndex> last_frame)
        : root_(std::move(root)), size_(size), last_frame_(last_frame) {}

    //   The level a frame needs is the highest digit of its own number: frame zero needs none, and no frame reaches
    //   past level six, because a frame is thirty-two bits.
    static std::size_t level_of(FrameIndex frame) {
        const auto bits = static_cast<std::uint32_t>(frame);
        return bits == 0 ? 0 : (std::bit_width(bits) - 1) / kKeyMapShift;
    }
    //   The level the root stands at is the last frame's own level: the map keeps no height of its own, so no write
    //   can leave the shape disagreeing with what it holds.
    std::size_t height() const { return last_frame_.has_value() ? level_of(*last_frame_) : 0; }
    //   A frame that needs a level this map does not build is not in it, and every frame it does hold sorts below
    //   that one: the leaf under the last level cannot tell the windows apart on its own.
    bool reaches_level_of(FrameIndex frame) const { return level_of(frame) <= height(); }
    //   What the cell holds after one write: this frame when it is past the last one, the old answer otherwise.
    static std::optional<FrameIndex> last_after_writing(const std::optional<FrameIndex> &last, FrameIndex frame) {
        return !last.has_value() || frame > *last ? std::optional<FrameIndex>(frame) : last;
    }
    static std::size_t slot_of(FrameIndex frame, std::size_t level) {
        return (static_cast<std::uint32_t>(frame) >> (kKeyMapShift * level)) & (kKeyMapBranching - 1);
    }
    static Slots slot_bit(std::size_t slot) { return Slots{1} << slot; }
    static bool holds(const Leaf &leaf, std::size_t slot) { return (leaf.present & slot_bit(slot)) != 0; }
    //   Every slot through this one, as a mask: the plain form would shift a word by its own width at the last slot,
    //   which is not something to lean on.
    static Slots slots_through(std::size_t slot) { return ~(~Slots{0} << slot) | slot_bit(slot); }
    static std::size_t group_size(const Group &group) { return 1 + (group.rest == nullptr ? 0 : group.rest->size()); }
    static std::size_t index_in(const Leaf &leaf, std::size_t slot) {
        return std::popcount(leaf.present & (slot_bit(slot) - 1));
    }
    static Identity leaf_identity(const Leaf &leaf);
    static Identity inner_identity(const Inner &inner);
    //   The one descent the three reads share: the group that frame carries, or null.
    static const Group *group_in(const std::shared_ptr<const Node> &node, std::size_t level, FrameIndex frame);
    static const T *at_or_before_in(const std::shared_ptr<const Node> &node, std::size_t level, FrameIndex frame);
    static const T *after_in(const std::shared_ptr<const Node> &node, std::size_t level, FrameIndex frame);
    static const T *first_in(const std::shared_ptr<const Node> &node, std::size_t level);
    static const T *last_in(const std::shared_ptr<const Node> &node, std::size_t level);
    static std::shared_ptr<const Node> set_in(const std::shared_ptr<const Node> &node, std::size_t level,
                                              const T &value, std::ptrdiff_t *delta);
    static std::shared_ptr<const Node> erase_in(const std::shared_ptr<const Node> &node, std::size_t level,
                                                FrameIndex frame, std::size_t *removed);
    //   The nodes one sequence builds: the frames arrive in path order, so a level's digit never falls inside a run
    //   and every node is hashed once instead of one path write per frame.
    static std::shared_ptr<const Node> a_subtree(const std::vector<Records> &frames, std::size_t from, std::size_t to,
                                                 std::size_t level);

    std::shared_ptr<const Node> root_;
    std::size_t size_ = 0;
    std::optional<FrameIndex> last_frame_;
};

template <class T, class Bytes> const Identity &PersistentKeyMap<T, Bytes>::identity() const {
    static const Identity empty = merkle_identity("persistent-key-map.empty", nullptr, 0, {});
    return root_ == nullptr ? empty : root_->identity;
}

template <class T, class Bytes> Identity PersistentKeyMap<T, Bytes>::leaf_identity(const Leaf &leaf) {
    CanonicalBytes payload;
    for (const Group &group : leaf.groups) {
        //   The frame stands in the payload, so a record's key is part of the value and not only the path it hangs on:
        //   an element type's own writer need not spell its frame for two maps of different keys to stay two values.
        payload.i64(group.first.frame);
        payload.size(group_size(group));
        const std::size_t first_at = payload.open_a_run();
        Bytes::write(payload, group.first);
        payload.close_run(first_at);
        if (group.rest == nullptr)
            continue;
        for (const T &record : *group.rest) {
            const std::size_t at = payload.open_a_run();
            Bytes::write(payload, record);
            payload.close_run(at);
        }
    }
    return merkle_identity("persistent-key-map.leaf", nullptr, 0, payload.value());
}

//   Only the slots a node holds are hashed, plus the mask that says which slots those are: an absent slot costs
//   nothing here, and the mask keeps two shapes with the same children in different slots from reading alike.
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
const typename PersistentKeyMap<T, Bytes>::Group *
PersistentKeyMap<T, Bytes>::group_in(const std::shared_ptr<const Node> &node, std::size_t level, FrameIndex frame) {
    if (node == nullptr)
        return nullptr;
    if (level == 0) {
        const auto &leaf = static_cast<const Leaf &>(*node);
        const std::size_t slot = slot_of(frame, 0);
        return holds(leaf, slot) ? &leaf.groups[index_in(leaf, slot)] : nullptr;
    }
    return group_in(static_cast<const Inner &>(*node).children[slot_of(frame, level)], level - 1, frame);
}

template <class T, class Bytes>
std::shared_ptr<const typename PersistentKeyMap<T, Bytes>::Node>
PersistentKeyMap<T, Bytes>::set_in(const std::shared_ptr<const Node> &node, std::size_t level, const T &value,
                                   std::ptrdiff_t *delta) {
    const FrameIndex frame = value.frame;
    if (level == 0) {
        const std::size_t slot = slot_of(frame, 0);
        if (node == nullptr) {
            *delta = 1;
            auto leaf = std::make_shared<Leaf>();
            leaf->groups.push_back(Group{value, nullptr});
            leaf->present = slot_bit(slot);
            leaf->identity = leaf_identity(*leaf);
            return leaf;
        }
        auto leaf = std::make_shared<Leaf>(static_cast<const Leaf &>(*node));
        const std::size_t index = index_in(*leaf, slot);
        *delta = 1;
        if (holds(*leaf, slot)) {
            *delta -= static_cast<std::ptrdiff_t>(group_size(leaf->groups[index]));
            leaf->groups[index] = Group{value, nullptr};
        } else {
            leaf->groups.insert(leaf->groups.begin() + static_cast<std::ptrdiff_t>(index), Group{value, nullptr});
            leaf->present |= slot_bit(slot);
        }
        leaf->identity = leaf_identity(*leaf);
        return leaf;
    }
    const std::size_t slot = slot_of(frame, level);
    auto inner =
        node == nullptr ? std::make_shared<Inner>() : std::make_shared<Inner>(static_cast<const Inner &>(*node));
    inner->children[slot] = set_in(inner->children[slot], level - 1, value, delta);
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
        if (!holds(leaf, slot))
            return node;
        const std::size_t index = index_in(leaf, slot);
        *removed = group_size(leaf.groups[index]);
        auto next = std::make_shared<Leaf>(leaf);
        next->groups.erase(next->groups.begin() + static_cast<std::ptrdiff_t>(index));
        next->present &= ~slot_bit(slot);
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
    for (std::size_t at = 0; at < kKeyMapBranching; at++) {
        if (next->children[at] != nullptr)
            any = true;
    }
    if (!any)
        return nullptr;
    next->identity = inner_identity(*next);
    return next;
}

template <class T, class Bytes> const T *PersistentKeyMap<T, Bytes>::find(FrameIndex frame) const {
    if (!reaches_level_of(frame))
        return nullptr;
    const Group *group = group_in(root_, height(), frame);
    return group == nullptr ? nullptr : &group->first;
}

template <class T, class Bytes> std::size_t PersistentKeyMap<T, Bytes>::count_at(FrameIndex frame) const {
    if (!reaches_level_of(frame))
        return 0;
    const Group *group = group_in(root_, height(), frame);
    return group == nullptr ? 0 : group_size(*group);
}

template <class T, class Bytes>
const T *PersistentKeyMap<T, Bytes>::first_in(const std::shared_ptr<const Node> &node, std::size_t level) {
    if (node == nullptr)
        return nullptr;
    if (level == 0) {
        const auto &leaf = static_cast<const Leaf &>(*node);
        return leaf.groups.empty() ? nullptr : &leaf.groups.front().first;
    }
    const auto &inner = static_cast<const Inner &>(*node);
    for (std::size_t slot = 0; slot < kKeyMapBranching; slot++) {
        if (const T *found = first_in(inner.children[slot], level - 1))
            return found;
    }
    return nullptr;
}

template <class T, class Bytes>
const T *PersistentKeyMap<T, Bytes>::last_in(const std::shared_ptr<const Node> &node, std::size_t level) {
    if (node == nullptr)
        return nullptr;
    if (level == 0) {
        const auto &leaf = static_cast<const Leaf &>(*node);
        return leaf.groups.empty() ? nullptr : &leaf.groups.back().first;
    }
    const auto &inner = static_cast<const Inner &>(*node);
    for (std::size_t slot = kKeyMapBranching; slot-- > 0;) {
        if (const T *found = last_in(inner.children[slot], level - 1))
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
        const Slots below = leaf.present & slots_through(slot);
        return below == 0 ? nullptr : &leaf.groups[std::popcount(below) - 1].first;
    }
    const auto &inner = static_cast<const Inner &>(*node);
    if (const T *found = at_or_before_in(inner.children[slot], level - 1, frame))
        return found;
    for (std::size_t at = slot; at-- > 0;) {
        if (const T *found = last_in(inner.children[at], level - 1))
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
        const std::size_t index = index_in(leaf, slot) + (holds(leaf, slot) ? 1 : 0);
        return index < leaf.groups.size() ? &leaf.groups[index].first : nullptr;
    }
    const auto &inner = static_cast<const Inner &>(*node);
    if (const T *found = after_in(inner.children[slot], level - 1, frame))
        return found;
    for (std::size_t at = slot + 1; at < kKeyMapBranching; at++) {
        if (const T *found = first_in(inner.children[at], level - 1))
            return found;
    }
    return nullptr;
}

template <class T, class Bytes> std::optional<FrameIndex> PersistentKeyMap<T, Bytes>::first_frame() const {
    const T *first = first_in(root_, height());
    return first == nullptr ? std::nullopt : std::optional<FrameIndex>(first->frame);
}

template <class T, class Bytes>
KeyNeighbourhoodOf<T> PersistentKeyMap<T, Bytes>::neighbourhood_of(FrameIndex frame) const {
    KeyNeighbourhoodOf<T> out;
    const std::size_t height = this->height();
    //   A stored frame is never negative, so a frame below zero is before every record this map carries and needs no
    //   walk: the first record is the only one it can read.
    if (frame < 0) {
        out.after = first_in(root_, height);
        return out;
    }
    if (!reaches_level_of(frame)) {
        out.at_or_before = last_in(root_, height);
        return out;
    }
    out.at_or_before = at_or_before_in(root_, height, frame);
    out.after = after_in(root_, height, frame);
    return out;
}

template <class T, class Bytes> PersistentKeyMap<T, Bytes> PersistentKeyMap<T, Bytes>::set(const T &value) const {
    const FrameIndex frame = value.frame;
    std::shared_ptr<const Node> root = root_;
    std::size_t height = this->height();
    const std::size_t needed = level_of(frame);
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
    root = set_in(root, height, value, &delta);
    return PersistentKeyMap(std::move(root), static_cast<std::size_t>(static_cast<std::ptrdiff_t>(size_) + delta),
                            last_after_writing(last_frame_, frame));
}

template <class T, class Bytes>
PersistentKeyMap<T, Bytes> PersistentKeyMap<T, Bytes>::erase(FrameIndex frame, std::size_t *removed) const {
    if (removed != nullptr)
        *removed = 0;
    if (!reaches_level_of(frame))
        return *this;
    const std::size_t height = this->height();
    std::size_t gone = 0;
    std::shared_ptr<const Node> root = erase_in(root_, height, frame, &gone);
    if (removed != nullptr)
        *removed = gone;
    if (gone == 0)
        return *this;
    std::optional<FrameIndex> last_frame = last_frame_;
    if (last_frame.has_value() && *last_frame == frame) {
        const T *last = last_in(root, height);
        last_frame = last == nullptr ? std::nullopt : std::optional<FrameIndex>(last->frame);
    }
    //   The levels the last frame no longer reaches hold one child at slot zero and nothing else, and that child
    //   already carries the identity this map reads at the top, so dropping them is a move, not a re-hash.
    if (last_frame.has_value()) {
        const std::size_t kept = level_of(*last_frame);
        for (std::size_t level = height; root != nullptr && level > kept; level--)
            root = static_cast<const Inner &>(*root).children[0];
    }
    return PersistentKeyMap(std::move(root), size_ - gone, last_frame);
}

template <class T, class Bytes>
PersistentKeyMap<T, Bytes> PersistentKeyMap<T, Bytes>::erase_all(std::vector<FrameIndex> frames) const {
    std::sort(frames.begin(), frames.end());
    frames.erase(std::unique(frames.begin(), frames.end()), frames.end());
    if (frames.empty() || root_ == nullptr)
        return *this;
    //   One erase copies and hashes one leaf and the path above it, and a leaf holds a level's branching of records at
    //   most; a rebuild copies and hashes every record this map keeps. The two meet when the run is a branching of a
    //   leaf's records against the whole map, so a narrower run erases frame by frame and a wider one rebuilds.
    if (frames.size() * kKeyMapBranching < size_) {
        PersistentKeyMap out = *this;
        for (const FrameIndex frame : frames)
            out = out.erase(frame);
        return out;
    }
    std::vector<T> kept;
    kept.reserve(size_);
    std::size_t at = 0;
    for_each([&](const T &record) {
        while (at < frames.size() && frames[at] < record.frame)
            at++;
        if (at == frames.size() || frames[at] != record.frame)
            kept.push_back(record);
    });
    //   The survivors arrive in canonical order and the sort is by frame alone, so the records of one frame stay in the
    //   order the map already held them in: the value is the one the same erases would leave, byte for byte.
    return from_a_sequence(std::move(kept), [](const T &a, const T &b) { return a.frame < b.frame; });
}

template <class T, class Bytes>
std::shared_ptr<const typename PersistentKeyMap<T, Bytes>::Node>
PersistentKeyMap<T, Bytes>::a_subtree(const std::vector<Records> &frames, std::size_t from, std::size_t to,
                                      std::size_t level) {
    if (level == 0) {
        auto leaf = std::make_shared<Leaf>();
        leaf->groups.reserve(to - from);
        for (std::size_t at = from; at < to; at++) {
            const Records records = frames[at];
            Group group{records.front(), nullptr};
            if (records.size() > 1)
                group.rest = std::make_shared<const std::vector<T>>(records.begin() + 1, records.end());
            leaf->present |= slot_bit(slot_of(records.front().frame, 0));
            leaf->groups.push_back(std::move(group));
        }
        leaf->identity = leaf_identity(*leaf);
        return leaf;
    }
    auto inner = std::make_shared<Inner>();
    std::size_t at = from;
    while (at < to) {
        const std::size_t slot = slot_of(frames[at].front().frame, level);
        std::size_t end = at + 1;
        while (end < to && slot_of(frames[end].front().frame, level) == slot)
            end++;
        inner->children[slot] = a_subtree(frames, at, end, level - 1);
        at = end;
    }
    inner->identity = inner_identity(*inner);
    return inner;
}

template <class T, class Bytes>
template <class Fn>
void PersistentKeyMap<T, Bytes>::records_at(FrameIndex frame, Fn &&fn) const {
    if (!reaches_level_of(frame))
        return;
    const Group *group = group_in(root_, height(), frame);
    if (group == nullptr)
        return;
    fn(group->first);
    if (group->rest != nullptr) {
        for (const T &record : *group->rest)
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
                for (const Group &group : leaf.groups) {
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
    Visit::go(root_, height(), fn);
}

template <class T, class Bytes> std::vector<T> PersistentKeyMap<T, Bytes>::to_a_sequence() const {
    std::vector<T> out;
    out.reserve(size_);
    for_each([&out](const T &record) { out.push_back(record); });
    return out;
}

template <class T, class Bytes>
template <class Before>
PersistentKeyMap<T, Bytes> PersistentKeyMap<T, Bytes>::from_a_sequence(std::vector<T> values, Before before) {
    //   The frame decides the order of frames and the caller decides the records of one frame, so the runs below are
    //   one frame each whatever the caller's own order says about two frames.
    std::stable_sort(values.begin(), values.end(), [&before](const T &a, const T &b) {
        return a.frame != b.frame ? a.frame < b.frame : before(a, b);
    });
    std::vector<Records> frames;
    for (std::size_t at = 0; at < values.size();) {
        std::size_t end = at + 1;
        while (end < values.size() && values[end].frame == values[at].frame)
            end++;
        frames.emplace_back(values.data() + at, end - at);
        at = end;
    }
    if (frames.empty())
        return PersistentKeyMap();
    const FrameIndex last = frames.back().front().frame;
    return PersistentKeyMap(a_subtree(frames, 0, frames.size(), level_of(last)), values.size(), last);
}

}
