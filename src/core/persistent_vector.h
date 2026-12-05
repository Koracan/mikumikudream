#pragma once

#include "core/merkle.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <memory>
#include <new>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {

constexpr std::size_t kVectorBranching = 32;
constexpr std::size_t kVectorShift = 5;

//   How one element type is written into bytes. Every element type specialises this once and the container below
//   is written once for all of them. An element that holds a container of its own writes that container's
//   identity here, not its bytes: a node then depends on its children's identities, and one write rebuilds one
//   path instead of every leaf under it.
template <class T> struct VectorElementBytes;

//   A number and a text are the byte convention itself, so the two element types that need no decision of their own
//   are written here and every vector of them answers an identity without a writer elsewhere.
template <> struct VectorElementBytes<int> {
    static void write(CanonicalBytes &out, const int &value) { out.i64(value); }
};
template <> struct VectorElementBytes<std::string> {
    static void write(CanonicalBytes &out, const std::string &value) { out.text(value); }
};

//   An immutable, structurally shared 32-way vector. Every node carries its own identity, made when the node is
//   made; there is no way to change a byte of a node afterwards, and no way to hand a node an identity.
template <class T, class Bytes = VectorElementBytes<T>> class PersistentVector {
  public:
    PersistentVector() : root_(empty_leaf()), height_(0), size_(0) {}

    static PersistentVector from_a_sequence(const std::vector<T> &values);

    std::size_t size() const { return size_; }
    bool empty() const { return size_ == 0; }
    const Identity &identity() const { return root_->identity; }
    //   A sequence is what its identity is, so two of them are the same value when their identities are.
    bool operator==(const PersistentVector &other) const {
        return size_ == other.size_ && root_->identity == other.root_->identity;
    }
    bool operator!=(const PersistentVector &other) const { return !(*this == other); }

    //   Precondition: index < size().
    const T &at(std::size_t index) const;
    //   The position of the first element equal to this one: size() when the vector holds none.
    std::size_t index_of(const T &value) const;

    PersistentVector set(std::size_t index, const T &value) const;
    PersistentVector push_back(const T &value) const;
    //   A run last, in one write: the sequence the same number of push_back calls would build, at the price of the
    //   nodes it fills instead of one rightmost path per element.
    PersistentVector push_back_all(const std::vector<T> &values) const;
    //   Removing one element shifts every later element down by one, so this rebuilds the leaves to the right of
    //   index: O(n) element copies, unlike set and push_back which rebuild one path. A track's key list is small
    //   enough that this is the cheap shape; a hole-per-node tree would make it O(log n) at the cost of an index
    //   that no longer divides by a power of two.
    PersistentVector erase(std::size_t index) const;

    std::vector<T> to_a_sequence() const;
    template <class Fn> void for_each(Fn &&fn) const;

  private:
    struct Node {
        virtual ~Node() = default;
        Identity identity;
        std::uint32_t count = 0;
        bool leaf = false;
    };
    struct Grown {
        std::shared_ptr<const Node> node;
        std::size_t used = 0;
    };
    //   A leaf holds exactly the elements it counts: the slots past count are raw storage and hold no object, so a
    //   write builds count elements and not kVectorBranching of them.
    struct Leaf : Node {
        Leaf() { this->leaf = true; }
        ~Leaf() override {
            T *held = elements();
            for (std::uint32_t i = 0; i < this->count; i++)
                held[i].~T();
        }
        Leaf(const Leaf &) = delete;
        Leaf &operator=(const Leaf &) = delete;

        T *elements() { return std::launder(reinterpret_cast<T *>(storage)); }
        const T *elements() const { return std::launder(reinterpret_cast<const T *>(storage)); }

        alignas(T) unsigned char storage[sizeof(T) * kVectorBranching];
    };
    struct Inner : Node {
        std::array<std::shared_ptr<const Node>, kVectorBranching> children;
    };

    PersistentVector(std::shared_ptr<const Node> root, std::size_t height, std::size_t size)
        : root_(std::move(root)), height_(height), size_(size) {}

    static std::size_t child_of(std::size_t index, std::size_t level) {
        return (index >> (kVectorShift * level)) & (kVectorBranching - 1);
    }
    static const std::shared_ptr<const Node> &empty_leaf();
    static void leaf_puts(Leaf &leaf, const T &value);
    static Identity leaf_identity(const Leaf &leaf);
    static Identity inner_identity(const Inner &inner);
    static std::shared_ptr<const Node> a_subtree(std::size_t level, const T &value);
    //   True when this node holds its whole capacity, so the node above it has to open a new child instead.
    static bool at_full_capacity(const std::shared_ptr<const Node> &node, std::size_t level);
    static const T &first_of(const std::shared_ptr<const Node> &node, std::size_t level);
    static std::shared_ptr<const Node> set_in(const std::shared_ptr<const Node> &node, std::size_t level,
                                              std::size_t index, const T &value);
    //   Null when this node is structurally full and cannot take one more element.
    static std::shared_ptr<const Node> push_in(const std::shared_ptr<const Node> &node, std::size_t level,
                                               const T &value);
    static Grown filled_with(std::size_t level, const T *values, std::size_t count);
    static Grown push_all_in(const std::shared_ptr<const Node> &node, std::size_t level, const T *values,
                             std::size_t count);
    static std::shared_ptr<const Node> erase_in(const std::shared_ptr<const Node> &node, std::size_t level,
                                                std::size_t index);
    static void collect(const std::shared_ptr<const Node> &node, std::vector<T> *out);
    template <class Fn> static void visit(const std::shared_ptr<const Node> &node, Fn &fn);

    std::shared_ptr<const Node> root_;
    std::size_t height_ = 0;
    std::size_t size_ = 0;
};

template <class T, class Bytes>
const std::shared_ptr<const typename PersistentVector<T, Bytes>::Node> &PersistentVector<T, Bytes>::empty_leaf() {
    static const std::shared_ptr<const Node> leaf = [] {
        auto empty = std::make_shared<Leaf>();
        empty->identity = merkle_identity("persistent-vector.leaf", nullptr, 0, {});
        return std::shared_ptr<const Node>(empty);
    }();
    return leaf;
}

template <class T, class Bytes> void PersistentVector<T, Bytes>::leaf_puts(Leaf &leaf, const T &value) {
    ::new (static_cast<void *>(leaf.elements() + leaf.count)) T(value);
    leaf.count++;
}

template <class T, class Bytes> Identity PersistentVector<T, Bytes>::leaf_identity(const Leaf &leaf) {
    CanonicalBytes payload;
    const T *const held = leaf.elements();
    for (std::uint32_t i = 0; i < leaf.count; i++) {
        const std::size_t at = payload.open_a_run();
        Bytes::write(payload, held[i]);
        payload.close_run(at);
    }
    return merkle_identity("persistent-vector.leaf", nullptr, 0, payload.value());
}

template <class T, class Bytes> Identity PersistentVector<T, Bytes>::inner_identity(const Inner &inner) {
    std::array<Identity, kVectorBranching> children;
    for (std::uint32_t i = 0; i < inner.count; i++)
        children[i] = inner.children[i]->identity;
    return merkle_identity("persistent-vector.node", children.data(), inner.count, {});
}

template <class T, class Bytes>
std::shared_ptr<const typename PersistentVector<T, Bytes>::Node>
PersistentVector<T, Bytes>::a_subtree(std::size_t level, const T &value) {
    if (level == 0) {
        auto leaf = std::make_shared<Leaf>();
        leaf_puts(*leaf, value);
        leaf->identity = leaf_identity(*leaf);
        return leaf;
    }
    auto inner = std::make_shared<Inner>();
    inner->children[0] = a_subtree(level - 1, value);
    inner->count = 1;
    inner->identity = inner_identity(*inner);
    return inner;
}

template <class T, class Bytes>
const T &PersistentVector<T, Bytes>::first_of(const std::shared_ptr<const Node> &node, std::size_t level) {
    const Node *held = node.get();
    while (level > 0) {
        held = static_cast<const Inner *>(held)->children[0].get();
        level--;
    }
    return static_cast<const Leaf *>(held)->elements()[0];
}

template <class T, class Bytes> const T &PersistentVector<T, Bytes>::at(std::size_t index) const {
    const Node *held = root_.get();
    for (std::size_t level = height_; level > 0; level--)
        held = static_cast<const Inner *>(held)->children[child_of(index, level)].get();
    return static_cast<const Leaf *>(held)->elements()[index & (kVectorBranching - 1)];
}

template <class T, class Bytes>
std::shared_ptr<const typename PersistentVector<T, Bytes>::Node>
PersistentVector<T, Bytes>::set_in(const std::shared_ptr<const Node> &node, std::size_t level, std::size_t index,
                                   const T &value) {
    if (node->leaf) {
        const Leaf &old = static_cast<const Leaf &>(*node);
        const std::uint32_t at = static_cast<std::uint32_t>(index & (kVectorBranching - 1));
        auto leaf = std::make_shared<Leaf>();
        for (std::uint32_t i = 0; i < old.count; i++)
            leaf_puts(*leaf, i == at ? value : old.elements()[i]);
        leaf->identity = leaf_identity(*leaf);
        return leaf;
    }
    auto inner = std::make_shared<Inner>(static_cast<const Inner &>(*node));
    const std::size_t child = child_of(index, level);
    inner->children[child] = set_in(static_cast<const Inner &>(*node).children[child], level - 1, index, value);
    inner->identity = inner_identity(*inner);
    return inner;
}

template <class T, class Bytes> std::size_t PersistentVector<T, Bytes>::index_of(const T &value) const {
    std::size_t at = 0;
    std::size_t found = size_;
    for_each([&](const T &one) {
        if (found == size_ && one == value)
            found = at;
        at++;
    });
    return found;
}

template <class T, class Bytes>
PersistentVector<T, Bytes> PersistentVector<T, Bytes>::set(std::size_t index, const T &value) const {
    return PersistentVector(set_in(root_, height_, index, value), height_, size_);
}

template <class T, class Bytes>
bool PersistentVector<T, Bytes>::at_full_capacity(const std::shared_ptr<const Node> &node, std::size_t level) {
    if (level == 0)
        return node->count == kVectorBranching;
    if (node->count != kVectorBranching)
        return false;
    return at_full_capacity(static_cast<const Inner &>(*node).children[kVectorBranching - 1], level - 1);
}

template <class T, class Bytes>
std::shared_ptr<const typename PersistentVector<T, Bytes>::Node>
PersistentVector<T, Bytes>::push_in(const std::shared_ptr<const Node> &node, std::size_t level, const T &value) {
    if (node->leaf) {
        if (node->count >= kVectorBranching)
            return nullptr;
        const Leaf &old = static_cast<const Leaf &>(*node);
        auto leaf = std::make_shared<Leaf>();
        for (std::uint32_t i = 0; i < old.count; i++)
            leaf_puts(*leaf, old.elements()[i]);
        leaf_puts(*leaf, value);
        leaf->identity = leaf_identity(*leaf);
        return leaf;
    }
    const auto &inner = static_cast<const Inner &>(*node);
    auto out = std::make_shared<Inner>(inner);
    if (at_full_capacity(inner.children[inner.count - 1], level - 1)) {
        if (inner.count == kVectorBranching)
            return nullptr;
        out->children[inner.count] = a_subtree(level - 1, value);
        out->count++;
    } else {
        out->children[inner.count - 1] = push_in(inner.children[inner.count - 1], level - 1, value);
    }
    out->identity = inner_identity(*out);
    return out;
}

template <class T, class Bytes> PersistentVector<T, Bytes> PersistentVector<T, Bytes>::push_back(const T &value) const {
    if (size_ == 0) {
        auto leaf = std::make_shared<Leaf>();
        leaf_puts(*leaf, value);
        leaf->identity = leaf_identity(*leaf);
        return PersistentVector(leaf, 0, 1);
    }
    if (std::shared_ptr<const Node> grown = push_in(root_, height_, value))
        return PersistentVector(std::move(grown), height_, size_ + 1);
    auto root = std::make_shared<Inner>();
    root->children[0] = root_;
    root->children[1] = a_subtree(height_, value);
    root->count = 2;
    root->identity = inner_identity(*root);
    return PersistentVector(root, height_ + 1, size_ + 1);
}

//   A fresh subtree that is full at every level but its rightmost path, so a node it is put under keeps the invariant
//   erase and at rely on: every child before the last one is full. It hands back how much of the run it took.
template <class T, class Bytes>
typename PersistentVector<T, Bytes>::Grown PersistentVector<T, Bytes>::filled_with(std::size_t level, const T *values,
                                                                                   std::size_t count) {
    if (level == 0) {
        auto leaf = std::make_shared<Leaf>();
        const std::size_t taken = count < kVectorBranching ? count : kVectorBranching;
        for (std::size_t i = 0; i < taken; i++)
            leaf_puts(*leaf, values[i]);
        leaf->identity = leaf_identity(*leaf);
        return Grown{std::shared_ptr<const Node>(leaf), taken};
    }
    auto inner = std::make_shared<Inner>();
    std::size_t used = 0;
    while (used < count && inner->count < kVectorBranching) {
        Grown child = filled_with(level - 1, values + used, count - used);
        inner->children[inner->count++] = std::move(child.node);
        used += child.used;
    }
    inner->identity = inner_identity(*inner);
    return Grown{std::shared_ptr<const Node>(inner), used};
}

template <class T, class Bytes>
typename PersistentVector<T, Bytes>::Grown
PersistentVector<T, Bytes>::push_all_in(const std::shared_ptr<const Node> &node, std::size_t level, const T *values,
                                        std::size_t count) {
    if (node->leaf) {
        const Leaf &old = static_cast<const Leaf &>(*node);
        if (old.count >= kVectorBranching)
            return Grown{node, 0};
        const std::size_t room = kVectorBranching - old.count;
        const std::size_t taken = count < room ? count : room;
        auto leaf = std::make_shared<Leaf>();
        for (std::uint32_t i = 0; i < old.count; i++)
            leaf_puts(*leaf, old.elements()[i]);
        for (std::size_t i = 0; i < taken; i++)
            leaf_puts(*leaf, values[i]);
        leaf->identity = leaf_identity(*leaf);
        return Grown{std::shared_ptr<const Node>(leaf), taken};
    }
    const auto &old = static_cast<const Inner &>(*node);
    if (old.count == kVectorBranching && at_full_capacity(old.children[old.count - 1], level - 1))
        return Grown{node, 0};
    auto out = std::make_shared<Inner>(old);
    std::size_t used = 0;
    if (!at_full_capacity(out->children[out->count - 1], level - 1)) {
        Grown child = push_all_in(out->children[out->count - 1], level - 1, values, count);
        used = child.used;
        out->children[out->count - 1] = std::move(child.node);
    }
    while (used < count && out->count < kVectorBranching) {
        Grown child = filled_with(level - 1, values + used, count - used);
        out->children[out->count++] = std::move(child.node);
        used += child.used;
    }
    out->identity = inner_identity(*out);
    return Grown{std::shared_ptr<const Node>(out), used};
}

template <class T, class Bytes>
PersistentVector<T, Bytes> PersistentVector<T, Bytes>::push_back_all(const std::vector<T> &values) const {
    if (values.empty())
        return *this;
    PersistentVector out = *this;
    std::size_t at = 0;
    while (at < values.size()) {
        Grown grown = push_all_in(out.root_, out.height_, values.data() + at, values.size() - at);
        if (grown.used != 0) {
            out = PersistentVector(std::move(grown.node), out.height_, out.size_ + grown.used);
            at += grown.used;
            continue;
        }
        Grown fresh = filled_with(out.height_, values.data() + at, values.size() - at);
        auto root = std::make_shared<Inner>();
        root->children[0] = out.root_;
        root->children[1] = std::move(fresh.node);
        root->count = 2;
        root->identity = inner_identity(*root);
        out = PersistentVector(std::shared_ptr<const Node>(root), out.height_ + 1, out.size_ + fresh.used);
        at += fresh.used;
    }
    return out;
}

template <class T, class Bytes>
std::shared_ptr<const typename PersistentVector<T, Bytes>::Node>
PersistentVector<T, Bytes>::erase_in(const std::shared_ptr<const Node> &node, std::size_t level, std::size_t index) {
    if (node->leaf) {
        const Leaf &old = static_cast<const Leaf &>(*node);
        const std::uint32_t at = static_cast<std::uint32_t>(index & (kVectorBranching - 1));
        auto leaf = std::make_shared<Leaf>();
        for (std::uint32_t i = 0; i < old.count; i++) {
            if (i != at)
                leaf_puts(*leaf, old.elements()[i]);
        }
        leaf->identity = leaf_identity(*leaf);
        return leaf;
    }
    const auto &inner = static_cast<const Inner &>(*node);
    auto out = std::make_shared<Inner>(inner);
    const std::size_t child = child_of(index, level);
    out->children[child] = erase_in(inner.children[child], level - 1, index);
    for (std::size_t k = child + 1; k < inner.count; k++) {
        const T first = first_of(out->children[k], level - 1);
        out->children[k] = erase_in(out->children[k], level - 1, 0);
        out->children[k - 1] = push_in(out->children[k - 1], level - 1, first);
    }
    if (out->children[inner.count - 1]->count == 0)
        out->count = inner.count - 1;
    out->identity = inner_identity(*out);
    return out;
}

template <class T, class Bytes> PersistentVector<T, Bytes> PersistentVector<T, Bytes>::erase(std::size_t index) const {
    if (size_ == 0)
        return *this;
    if (size_ == 1)
        return PersistentVector();
    std::shared_ptr<const Node> root = erase_in(root_, height_, index);
    std::size_t height = height_;
    while (!root->leaf && root->count == 1) {
        root = static_cast<const Inner &>(*root).children[0];
        height--;
    }
    return PersistentVector(std::move(root), height, size_ - 1);
}

template <class T, class Bytes>
void PersistentVector<T, Bytes>::collect(const std::shared_ptr<const Node> &node, std::vector<T> *out) {
    if (node->leaf) {
        const auto &leaf = static_cast<const Leaf &>(*node);
        const T *const held = leaf.elements();
        for (std::uint32_t i = 0; i < leaf.count; i++)
            out->push_back(held[i]);
        return;
    }
    const auto &inner = static_cast<const Inner &>(*node);
    for (std::uint32_t i = 0; i < inner.count; i++)
        collect(inner.children[i], out);
}

template <class T, class Bytes> std::vector<T> PersistentVector<T, Bytes>::to_a_sequence() const {
    std::vector<T> out;
    out.reserve(size_);
    collect(root_, &out);
    return out;
}

template <class T, class Bytes> template <class Fn> void PersistentVector<T, Bytes>::for_each(Fn &&fn) const {
    visit(root_, fn);
}

template <class T, class Bytes>
template <class Fn>
void PersistentVector<T, Bytes>::visit(const std::shared_ptr<const Node> &node, Fn &fn) {
    if (node->leaf) {
        const auto &leaf = static_cast<const Leaf &>(*node);
        const T *const held = leaf.elements();
        for (std::uint32_t i = 0; i < leaf.count; i++)
            fn(held[i]);
        return;
    }
    const auto &inner = static_cast<const Inner &>(*node);
    for (std::uint32_t i = 0; i < inner.count; i++)
        visit(inner.children[i], fn);
}

template <class T, class Bytes>
PersistentVector<T, Bytes> PersistentVector<T, Bytes>::from_a_sequence(const std::vector<T> &values) {
    if (values.empty())
        return PersistentVector();
    std::vector<std::shared_ptr<const Node>> level;
    for (std::size_t at = 0; at < values.size(); at += kVectorBranching) {
        auto leaf = std::make_shared<Leaf>();
        const std::size_t taken = values.size() - at < kVectorBranching ? values.size() - at : kVectorBranching;
        for (std::size_t i = 0; i < taken; i++)
            leaf_puts(*leaf, values[at + i]);
        leaf->identity = leaf_identity(*leaf);
        level.push_back(std::move(leaf));
    }
    std::size_t height = 0;
    while (level.size() > 1) {
        std::vector<std::shared_ptr<const Node>> up;
        for (std::size_t at = 0; at < level.size(); at += kVectorBranching) {
            auto inner = std::make_shared<Inner>();
            const std::size_t taken = level.size() - at < kVectorBranching ? level.size() - at : kVectorBranching;
            for (std::size_t i = 0; i < taken; i++)
                inner->children[i] = std::move(level[at + i]);
            inner->count = static_cast<std::uint32_t>(taken);
            inner->identity = inner_identity(*inner);
            up.push_back(std::move(inner));
        }
        level = std::move(up);
        height++;
    }
    return PersistentVector(std::move(level[0]), height, values.size());
}

}
