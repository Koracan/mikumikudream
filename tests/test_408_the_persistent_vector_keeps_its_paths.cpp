// Machine-readable lines: one line per case, one fact per cell. The judge reads these lines only.
//
// This instrument exercises the immutable 32-way vector the two inputs are built out of. It reports, per case,
// the element sequence against a std::vector mirror, the identity the container made for that content, and how
// many element bytes one write had to hash again.
#include "session/persistent_vector.h"

#include <cstdio>
#include <string>
#include <vector>

namespace {

namespace session = mmdm::session;

long long g_element_writes = 0;

struct Counted {
    long long value = 0;
};

struct CountedBytes {
    static void write(session::CanonicalBytes &out, const Counted &value) {
        g_element_writes++;
        out.i64(value.value);
    }
};

using Vector = session::PersistentVector<Counted, CountedBytes>;

std::vector<std::string> g_lines;

std::vector<Counted> the_numbers(std::size_t count) {
    std::vector<Counted> out;
    out.reserve(count);
    for (std::size_t i = 0; i < count; i++)
        out.push_back(Counted{static_cast<long long>(i) * 7 + 3});
    return out;
}

long long mismatches_against(const Vector &vector, const std::vector<Counted> &mirror) {
    if (vector.size() != mirror.size())
        return 1;
    long long bad = 0;
    for (std::size_t i = 0; i < mirror.size(); i++) {
        if (vector.at(i).value != mirror[i].value)
            bad++;
    }
    return bad;
}

Vector built_by_pushing(const std::vector<Counted> &values) {
    Vector vector;
    for (const Counted &value : values)
        vector = vector.push_back(value);
    return vector;
}

struct Case {
    std::string name;
    std::size_t size = 0;
    std::string identity;
    long long mismatches = 0;
    long long rehashed = 0;
    std::string old_identity = "-";
    long long old_mismatches = 0;
    std::string other_identity = "-";
};

void keep(Case one) {
    char line[512];
    std::snprintf(line, sizeof(line),
                  "VECTOR case=%s size=%zu identity=%s mismatches=%lld rehashed=%lld old_identity=%s"
                  " old_mismatches=%lld other_identity=%s cells=8",
                  one.name.c_str(), one.size, one.identity.c_str(), one.mismatches, one.rehashed,
                  one.old_identity.c_str(), one.old_mismatches, one.other_identity.c_str());
    g_lines.push_back(line);
}

void the_boundaries() {
    const std::size_t sizes[] = {0, 1, 2, 31, 32, 33, 63, 64, 65, 1023, 1024, 1025, 32768, 32769};
    for (std::size_t size : sizes) {
        const std::vector<Counted> mirror = the_numbers(size);
        g_element_writes = 0;
        const Vector pushed = built_by_pushing(mirror);
        const long long push_writes = g_element_writes;
        g_element_writes = 0;
        const Vector bulk = Vector::from_a_sequence(mirror);
        const long long bulk_writes = g_element_writes;
        Case push;
        push.name = "boundary-" + std::to_string(size) + "-push";
        push.size = pushed.size();
        push.identity = pushed.identity().hex();
        push.mismatches = mismatches_against(pushed, mirror);
        push.rehashed = push_writes;
        push.other_identity = bulk.identity().hex();
        keep(push);
        Case built;
        built.name = "boundary-" + std::to_string(size) + "-bulk";
        built.size = bulk.size();
        built.identity = bulk.identity().hex();
        built.mismatches = mismatches_against(bulk, mirror);
        built.rehashed = bulk_writes;
        built.other_identity = pushed.identity().hex();
        keep(built);
    }
}

void the_writes() {
    const std::size_t size = 100000;
    const std::vector<Counted> before = the_numbers(size);
    const Vector vector = Vector::from_a_sequence(before);

    // One element in the middle of a 100000 element sequence: one leaf is written again, not the sequence.
    std::vector<Counted> mirror = before;
    const std::size_t middle = size / 2;
    mirror[middle] = Counted{-1};
    g_element_writes = 0;
    const Vector after_set = vector.set(middle, Counted{-1});
    Case set;
    set.name = "set-100000-middle";
    set.size = after_set.size();
    set.identity = after_set.identity().hex();
    set.mismatches = mismatches_against(after_set, mirror);
    set.rehashed = g_element_writes;
    set.old_identity = vector.identity().hex();
    set.old_mismatches = mismatches_against(vector, before);
    keep(set);

    // Writing the value that is already there is the same value: the identity does not move.
    g_element_writes = 0;
    const Vector same_again = after_set.set(middle, Counted{-1});
    Case same;
    same.name = "set-the-same-value";
    same.size = same_again.size();
    same.identity = same_again.identity().hex();
    same.mismatches = mismatches_against(same_again, mirror);
    same.rehashed = g_element_writes;
    same.old_identity = after_set.identity().hex();
    same.other_identity = after_set.identity().hex();
    keep(same);

    // Appending one element past a tree whose last leaf is full.
    std::vector<Counted> longer = mirror;
    longer.push_back(Counted{12345});
    g_element_writes = 0;
    const Vector after_push = after_set.push_back(Counted{12345});
    Case push;
    push.name = "push-100001";
    push.size = after_push.size();
    push.identity = after_push.identity().hex();
    push.mismatches = mismatches_against(after_push, longer);
    push.rehashed = g_element_writes;
    push.old_identity = after_set.identity().hex();
    push.old_mismatches = mismatches_against(after_set, mirror);
    keep(push);

    // Removing one element: every later element moves down one, so this one is the expensive write.
    std::vector<Counted> removed = longer;
    removed.erase(removed.begin() + static_cast<std::ptrdiff_t>(middle));
    g_element_writes = 0;
    const Vector after_erase = after_push.erase(middle);
    Case erase;
    erase.name = "erase-100001-middle";
    erase.size = after_erase.size();
    erase.identity = after_erase.identity().hex();
    erase.mismatches = mismatches_against(after_erase, removed);
    erase.rehashed = g_element_writes;
    erase.old_identity = after_push.identity().hex();
    erase.old_mismatches = mismatches_against(after_push, longer);
    keep(erase);

    // The first and the last element of a sequence, and every size around a branch boundary.
    for (std::size_t at : {std::size_t(0), std::size_t(31), std::size_t(32), std::size_t(33)}) {
        std::vector<Counted> small_mirror = the_numbers(at + 1);
        const Vector small = Vector::from_a_sequence(small_mirror);
        small_mirror[at] = Counted{at == 0 ? 424242 : -424242};
        g_element_writes = 0;
        const Vector changed = small.set(at, small_mirror[at]);
        Case one;
        one.name = "set-small-" + std::to_string(at);
        one.size = changed.size();
        one.identity = changed.identity().hex();
        one.mismatches = mismatches_against(changed, small_mirror);
        one.rehashed = g_element_writes;
        one.old_identity = small.identity().hex();
        keep(one);
        std::vector<Counted> shorter = the_numbers(at + 1);
        shorter.erase(shorter.begin() + static_cast<std::ptrdiff_t>(at));
        g_element_writes = 0;
        const Vector erased = small.erase(at);
        Case gone;
        gone.name = "erase-small-" + std::to_string(at);
        gone.size = erased.size();
        gone.identity = erased.identity().hex();
        gone.mismatches = mismatches_against(erased, shorter);
        gone.rehashed = g_element_writes;
        gone.old_identity = small.identity().hex();
        keep(gone);
    }

    // Same content, two roads: the identity is the content, not the shape the writes left behind.
    const std::vector<Counted> one_road = the_numbers(40);
    const Vector pushed_one_road = built_by_pushing(one_road);
    const Vector written_back = Vector::from_a_sequence(the_numbers(41)).erase(40).set(39, one_road[39]);
    Case two_roads;
    two_roads.name = "same-content-two-roads";
    two_roads.size = pushed_one_road.size();
    two_roads.identity = pushed_one_road.identity().hex();
    two_roads.other_identity = written_back.identity().hex();
    keep(two_roads);

    // Order is content.
    const Vector forwards = Vector::from_a_sequence({Counted{1}, Counted{2}});
    const Vector backwards = Vector::from_a_sequence({Counted{2}, Counted{1}});
    Case order;
    order.name = "order-is-content";
    order.size = forwards.size();
    order.identity = forwards.identity().hex();
    order.other_identity = backwards.identity().hex();
    keep(order);

    // The empty sequence is one value, however it was reached.
    const Vector emptied = Vector::from_a_sequence({Counted{9}}).erase(0);
    const Vector nothing;
    Case empty;
    empty.name = "empty-is-one-value";
    empty.size = nothing.size();
    empty.identity = nothing.identity().hex();
    empty.other_identity = emptied.identity().hex();
    keep(empty);
}

}

int main() {
    the_boundaries();
    the_writes();
    std::printf("INSTRUMENT version=1 lines=%zu cells=2\n", g_lines.size());
    for (const std::string &line : g_lines)
        std::printf("%s\n", line.c_str());
    return 0;
}
