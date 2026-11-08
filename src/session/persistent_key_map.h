#pragma once

#include "session/merkle.h"
#include "session/persistent_vector.h"

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <utility>
#include <vector>

namespace mmdm {
namespace session {

constexpr std::size_t kKeyMapBranching = 32;
constexpr std::size_t kKeyMapShift = 5;
//   32 bits of frame at five bits a level: seven levels, so a lookup, a write and an erase are at most seven nodes
//   deep and a write rebuilds at most seven of them, whatever the track holds.
constexpr std::size_t kKeyMapLevels = 7;

//   An immutable map from a frame to one key, structurally shared and sparse: an absent subtree is a null pointer
//   and no element stands in for it. The frame is the path, so the same keys are the same value however they were
//   reached, and deleting a key moves no element. The element type carries its frame in a member named frame.
template <class T, class Bytes = VectorElementBytes<T>> class PersistentKeyMap {
  public:
    PersistentKeyMap() = default;

    //   The canonical order: the caller says which of two keys comes first, so a sequence carrying one frame twice
    //   keeps the same key whichever order it was written in.
    template <class Before> static PersistentKeyMap from_a_sequence(std::vector<T> values, Before before);

    std::size_t size() const { return size_; }
    bool empty() const { return size_ == 0; }
    const Identity &identity() const;

    //   Null means this frame carries no key.
    const T *find(FrameIndex frame) const;
    PersistentKeyMap set(FrameIndex frame, const T &value) const;
    //   A frame that carries no key leaves this value untouched, byte for byte.
    PersistentKeyMap erase(FrameIndex frame) const;

    //   Ascending frame order.
    template <class Fn> void for_each(Fn &&fn) const;
    std::vector<T> to_a_sequence() const;

  private:
    struct Node {
        virtual ~Node() = default;
        Identity identity;
        bool leaf = false;
    };
    struct Leaf : Node {
        Leaf() { this->leaf = true; }
        std::array<T, kKeyMapBranching> values;
        std::uint32_t present = 0;
    };
    struct Inner : Node {
        std::array<std::shared_ptr<const Node>, kKeyMapBranching> children;
    };

    PersistentKeyMap(std::shared_ptr<const Node> root, std::size_t size) : root_(std::move(root)), size_(size) {}

    static std::size_t slot_of(FrameIndex frame, std::size_t level) {
        return (static_cast<std::uint32_t>(frame) >> (kKeyMapShift * level)) & (kKeyMapBranching - 1);
    }
    static Identity leaf_identity(const Leaf &leaf);
    static Identity inner_identity(const Inner &inner);
    static std::shared_ptr<const Node> a_leaf(FrameIndex frame, const T &value);
    static const T *find_in(const std::shared_ptr<const Node> &node, std::size_t level, FrameIndex frame);
    static std::shared_ptr<const Node> set_in(const std::shared_ptr<const Node> &node, std::size_t level,
                                              FrameIndex frame, const T &value, bool *added);
    static std::shared_ptr<const Node> erase_in(const std::shared_ptr<const Node> &node, std::size_t level,
                                                FrameIndex frame, bool *removed);
    static void walk(const std::shared_ptr<const Node> &node, std::size_t level, std::vector<T> *out);

    std::shared_ptr<const Node> root_;
    std::size_t size_ = 0;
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
        const std::size_t at = payload.open_a_run();
        Bytes::write(payload, leaf.values[slot]);
        payload.close_the_run(at);
    }
    return merkle_identity("persistent-key-map.leaf", nullptr, 0, payload.value());
}

template <class T, class Bytes> Identity PersistentKeyMap<T, Bytes>::inner_identity(const Inner &inner) {
    std::array<Identity, kKeyMapBranching> children;
    for (std::size_t slot = 0; slot < kKeyMapBranching; slot++) {
        if (inner.children[slot] != nullptr)
            children[slot] = inner.children[slot]->identity;
    }
    return merkle_identity("persistent-key-map.node", children.data(), children.size(), std::string());
}

template <class T, class Bytes>
std::shared_ptr<const typename PersistentKeyMap<T, Bytes>::Node> PersistentKeyMap<T, Bytes>::a_leaf(FrameIndex frame,
                                                                                                    const T &value) {
    auto leaf = std::make_shared<Leaf>();
    const std::size_t slot = slot_of(frame, 0);
    leaf->values[slot] = value;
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
        return (leaf.present & (1u << slot)) != 0 ? &leaf.values[slot] : nullptr;
    }
    return find_in(static_cast<const Inner &>(*node).children[slot_of(frame, level)], level - 1, frame);
}

template <class T, class Bytes>
std::shared_ptr<const typename PersistentKeyMap<T, Bytes>::Node>
PersistentKeyMap<T, Bytes>::set_in(const std::shared_ptr<const Node> &node, std::size_t level, FrameIndex frame,
                                   const T &value, bool *added) {
    if (level == 0) {
        if (node == nullptr) {
            *added = true;
            return a_leaf(frame, value);
        }
        const std::size_t slot = slot_of(frame, 0);
        auto leaf = std::make_shared<Leaf>(static_cast<const Leaf &>(*node));
        if ((leaf->present & (1u << slot)) == 0) {
            leaf->present |= 1u << slot;
            *added = true;
        }
        leaf->values[slot] = value;
        leaf->identity = leaf_identity(*leaf);
        return leaf;
    }
    const std::size_t slot = slot_of(frame, level);
    auto inner =
        node == nullptr ? std::make_shared<Inner>() : std::make_shared<Inner>(static_cast<const Inner &>(*node));
    inner->children[slot] = set_in(inner->children[slot], level - 1, frame, value, added);
    inner->identity = inner_identity(*inner);
    return inner;
}

template <class T, class Bytes>
std::shared_ptr<const typename PersistentKeyMap<T, Bytes>::Node>
PersistentKeyMap<T, Bytes>::erase_in(const std::shared_ptr<const Node> &node, std::size_t level, FrameIndex frame,
                                     bool *removed) {
    if (node == nullptr)
        return nullptr;
    if (level == 0) {
        const std::size_t slot = slot_of(frame, 0);
        const auto &leaf = static_cast<const Leaf &>(*node);
        if ((leaf.present & (1u << slot)) == 0)
            return node;
        *removed = true;
        auto next = std::make_shared<Leaf>(leaf);
        next->present &= ~(1u << slot);
        next->values[slot] = T();
        if (next->present == 0)
            return nullptr;
        next->identity = leaf_identity(*next);
        return next;
    }
    const std::size_t slot = slot_of(frame, level);
    const auto &inner = static_cast<const Inner &>(*node);
    std::shared_ptr<const Node> child = erase_in(inner.children[slot], level - 1, frame, removed);
    if (!*removed)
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
    return find_in(root_, kKeyMapLevels - 1, frame);
}

template <class T, class Bytes>
PersistentKeyMap<T, Bytes> PersistentKeyMap<T, Bytes>::set(FrameIndex frame, const T &value) const {
    bool added = false;
    std::shared_ptr<const Node> root = set_in(root_, kKeyMapLevels - 1, frame, value, &added);
    return PersistentKeyMap(std::move(root), size_ + (added ? 1 : 0));
}

template <class T, class Bytes> PersistentKeyMap<T, Bytes> PersistentKeyMap<T, Bytes>::erase(FrameIndex frame) const {
    bool removed = false;
    std::shared_ptr<const Node> root = erase_in(root_, kKeyMapLevels - 1, frame, &removed);
    if (!removed)
        return *this;
    return PersistentKeyMap(std::move(root), size_ - 1);
}

template <class T, class Bytes>
void PersistentKeyMap<T, Bytes>::walk(const std::shared_ptr<const Node> &node, std::size_t level, std::vector<T> *out) {
    if (node == nullptr)
        return;
    if (level == 0) {
        const auto &leaf = static_cast<const Leaf &>(*node);
        for (std::size_t slot = 0; slot < kKeyMapBranching; slot++) {
            if ((leaf.present & (1u << slot)) != 0)
                out->push_back(leaf.values[slot]);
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
    walk(root_, kKeyMapLevels - 1, &out);
    return out;
}

template <class T, class Bytes> template <class Fn> void PersistentKeyMap<T, Bytes>::for_each(Fn &&fn) const {
    struct Visit {
        static void go(const std::shared_ptr<const Node> &node, std::size_t level, Fn &visit) {
            if (node == nullptr)
                return;
            if (level == 0) {
                const auto &leaf = static_cast<const Leaf &>(*node);
                for (std::size_t slot = 0; slot < kKeyMapBranching; slot++) {
                    if ((leaf.present & (1u << slot)) != 0)
                        visit(leaf.values[slot]);
                }
                return;
            }
            const auto &inner = static_cast<const Inner &>(*node);
            for (std::size_t slot = 0; slot < kKeyMapBranching; slot++)
                go(inner.children[slot], level - 1, visit);
        }
    };
    Visit::go(root_, kKeyMapLevels - 1, fn);
}

template <class T, class Bytes>
template <class Before>
PersistentKeyMap<T, Bytes> PersistentKeyMap<T, Bytes>::from_a_sequence(std::vector<T> values, Before before) {
    std::stable_sort(values.begin(), values.end(), before);
    PersistentKeyMap map;
    for (const T &value : values)
        map = map.set(value.frame, value);
    return map;
}

}
}
