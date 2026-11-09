// Machine-readable lines: one line per case, one fact per cell. The judge reads these lines only.
//
// This instrument exercises the two containers the two inputs are built out of: the immutable 32-way vector (the
// model list and the track list) and the immutable frame-keyed map (one track's keys). Per case it reports the
// content against a std::vector mirror, the identity the container made for that content, and what one write or
// one delete costs in elements touched, so a cost that grows with the length shows up as a number.
#include "core/persistent_key_map.h"
#include "core/persistent_vector.h"

#include <algorithm>
#include <cstdio>
#include <string>
#include <vector>

namespace {


long long g_element_writes = 0;

struct Counted {
    long long value = 0;
};

struct CountedBytes {
    static void write(mmdm::CanonicalBytes &out, const Counted &value) {
        g_element_writes++;
        out.i64(value.value);
    }
};

using Vector = mmdm::PersistentVector<Counted, CountedBytes>;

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

    // The dense vector's red arm: deleting one element moves every later one, so this reading is the length of the
    // track. The frame-keyed map's delete below is the same measurement on the container the key lists use.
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

    const std::vector<Counted> one_road = the_numbers(40);
    const Vector pushed_one_road = built_by_pushing(one_road);
    const Vector written_back = Vector::from_a_sequence(the_numbers(41)).erase(40).set(39, one_road[39]);
    Case two_roads;
    two_roads.name = "same-content-two-roads";
    two_roads.size = pushed_one_road.size();
    two_roads.identity = pushed_one_road.identity().hex();
    two_roads.other_identity = written_back.identity().hex();
    keep(two_roads);

    const Vector forwards = Vector::from_a_sequence({Counted{1}, Counted{2}});
    const Vector backwards = Vector::from_a_sequence({Counted{2}, Counted{1}});
    Case order;
    order.name = "order-is-content";
    order.size = forwards.size();
    order.identity = forwards.identity().hex();
    order.other_identity = backwards.identity().hex();
    keep(order);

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
// ---------------------------------------------------------------------------------------------------------------
// The frame-keyed map the key lists are made of. Same shape of reading: content against a mirror, the identity the
// container made, and what one write and one delete cost in elements touched, so a cost that grows with the track
// length shows up as a number.
namespace {

long long g_hashed = 0;
long long g_copied = 0;
long long g_made = 0;

struct Keyed {
    long long value = 0;
    mmdm::FrameIndex frame = 0;
    int record = -1;

    Keyed() { g_made++; }
    Keyed(const Keyed &other) : value(other.value), frame(other.frame), record(other.record) { g_copied++; }
    Keyed &operator=(const Keyed &other) {
        value = other.value;
        frame = other.frame;
        record = other.record;
        return *this;
    }
    ~Keyed() = default;
};

Keyed a_key(mmdm::FrameIndex frame, long long value, int record = -1) {
    Keyed key;
    key.frame = frame;
    key.value = value;
    key.record = record;
    return key;
}

struct KeyedBytes {
    static void write(mmdm::CanonicalBytes &out, const Keyed &value) {
        g_hashed++;
        out.i64(value.value);
        out.i64(value.record);
    }
};

using KeyMap = mmdm::PersistentKeyMap<Keyed, KeyedBytes>;

//   The canonical order a track's records are kept in: frame ascending, and two records at one frame decided by the
//   record they came from (a record an edit wrote carries none and comes after the ones a file carried).
bool by_frame(const Keyed &a, const Keyed &b) {
    if (a.frame != b.frame)
        return a.frame < b.frame;
    const bool a_from_a_file = a.record >= 0;
    const bool b_from_a_file = b.record >= 0;
    if (a_from_a_file != b_from_a_file)
        return a_from_a_file;
    return a.record < b.record;
}

std::vector<Keyed> the_keys(std::size_t count) {
    std::vector<Keyed> out;
    out.reserve(count);
    for (std::size_t i = 0; i < count; i++)
        out.push_back(a_key(static_cast<mmdm::FrameIndex>(i), static_cast<long long>(i) * 3 + 1));
    return out;
}

long long mismatches_against(const KeyMap &map, const std::vector<Keyed> &mirror) {
    long long bad = 0;
    for (const Keyed &key : mirror) {
        const Keyed *held = map.find(key.frame);
        if (held == nullptr || held->value != key.value)
            bad++;
    }
    const std::vector<Keyed> ascending = map.to_a_sequence();
    if (ascending.size() != mirror.size())
        return bad + 1;
    for (std::size_t i = 0; i < ascending.size(); i++) {
        if (ascending[i].frame != mirror[i].frame || ascending[i].value != mirror[i].value)
            bad++;
    }
    return bad;
}

struct Cost {
    long long hashed = 0;
    long long copied = 0;
    long long made = 0;
};

void reset_the_counters() {
    g_hashed = 0;
    g_copied = 0;
    g_made = 0;
}

Cost the_counters() { return Cost{g_hashed, g_copied, g_made}; }

void keep_map(const char *name, std::size_t keys, const KeyMap &map, long long mismatches, Cost cost,
              const std::string &other_identity = "-", std::size_t removed = 0) {
    char line[512];
    std::snprintf(line, sizeof(line),
                  "KEYMAP case=%s keys=%zu identity=%s hashed=%lld copied=%lld made=%lld mismatches=%lld"
                  " removed=%zu other_identity=%s cells=9",
                  name, keys, map.identity().hex().c_str(), cost.hashed, cost.copied, cost.made, mismatches,
                  removed, other_identity.c_str());
    g_lines.push_back(line);
}

void the_key_map() {
    const KeyMap nothing;
    KeyMap emptied = nothing.set(7, a_key(7, 99));
    reset_the_counters();
    emptied = emptied.erase(7);
    const Cost emptied_cost = the_counters();
    keep_map("empty", nothing.size(), nothing, 0, Cost{});
    keep_map("empty-reached-by-a-delete", emptied.size(), emptied, 0, emptied_cost, nothing.identity().hex());

    reset_the_counters();
    const KeyMap far = nothing.set(0, a_key(0, 1)).set(1000000, a_key(1000000, 2));
    keep_map("far-apart", far.size(), far, mismatches_against(far, {a_key(0, 1), a_key(1000000, 2)}),
             the_counters());

    std::vector<Keyed> boundary;
    for (mmdm::FrameIndex frame : {30, 31, 32, 33})
        boundary.push_back(a_key(frame, static_cast<long long>(frame) * 10));
    const KeyMap around = KeyMap::from_a_sequence(boundary, by_frame);
    keep_map("around-a-branch", around.size(), around, mismatches_against(around, boundary), Cost{});

    const std::vector<Keyed> many = the_keys(100000);
    const KeyMap big = KeyMap::from_a_sequence(many, by_frame);
    std::vector<Keyed> written_mirror = many;
    written_mirror[50000] = a_key(many[50000].frame, -1);
    reset_the_counters();
    const KeyMap big_written = big.set(many[50000].frame, written_mirror[50000]);
    const Cost big_write = the_counters();
    keep_map("set-100000", big_written.size(), big_written, mismatches_against(big_written, written_mirror),
             big_write, big.identity().hex());

    const std::vector<Keyed> thirty_two = the_keys(32);
    const KeyMap small = KeyMap::from_a_sequence(thirty_two, by_frame);
    std::vector<Keyed> small_mirror = thirty_two;
    small_mirror[16] = a_key(16, -1);
    reset_the_counters();
    const KeyMap small_written = small.set(16, small_mirror[16]);
    const Cost small_write = the_counters();
    keep_map("set-32", small_written.size(), small_written, mismatches_against(small_written, small_mirror),
             small_write, small.identity().hex());

    std::vector<Keyed> deleted_mirror = many;
    deleted_mirror.erase(deleted_mirror.begin() + 50000);
    reset_the_counters();
    const KeyMap big_erased = big.erase(many[50000].frame);
    const Cost big_erase = the_counters();
    keep_map("erase-100000", big_erased.size(), big_erased, mismatches_against(big_erased, deleted_mirror),
             big_erase, big.identity().hex());

    std::vector<Keyed> small_deleted = thirty_two;
    small_deleted.erase(small_deleted.begin() + 16);
    reset_the_counters();
    const KeyMap small_erased = small.erase(16);
    const Cost small_erase = the_counters();
    keep_map("erase-32", small_erased.size(), small_erased, mismatches_against(small_erased, small_deleted),
             small_erase, small.identity().hex());

    reset_the_counters();
    const KeyMap untouched = big.erase(999999999);
    keep_map("erase-absent", untouched.size(), untouched, 0, the_counters(), big.identity().hex());

    const std::vector<Keyed> thousand = the_keys(1000);
    const KeyMap forwards = KeyMap::from_a_sequence(thousand, by_frame);
    std::vector<Keyed> backwards = thousand;
    std::reverse(backwards.begin(), backwards.end());
    const KeyMap from_backwards = KeyMap::from_a_sequence(backwards, by_frame);
    keep_map("two-roads", from_backwards.size(), from_backwards, mismatches_against(from_backwards, thousand),
             Cost{}, forwards.identity().hex());

    // A frame a file repeated keeps every record it carried, in canonical order; a write replaces that frame's
    // records with the one it writes, and a delete takes them all and says how many went.
    std::vector<Keyed> repeated;
    repeated.push_back(a_key(10, 5, 2));
    repeated.push_back(a_key(10, 7, 0));
    repeated.push_back(a_key(10, 9, 1));
    repeated.push_back(a_key(11, 11, 0));
    repeated.push_back(a_key(12, 13, 0));
    const KeyMap with_a_group = KeyMap::from_a_sequence(repeated, by_frame);
    const std::vector<Keyed> canonical = {a_key(10, 7, 0), a_key(10, 9, 1), a_key(10, 5, 2), a_key(11, 11, 0),
                                          a_key(12, 13, 0)};
    long long group_bad = 0;
    if (with_a_group.count_at(10) != 3 || with_a_group.find(10) == nullptr || with_a_group.find(10)->value != 7)
        group_bad++;
    const std::vector<Keyed> group_order = with_a_group.to_a_sequence();
    if (group_order.size() != canonical.size())
        group_bad++;
    for (std::size_t i = 0; i < group_order.size() && i < canonical.size(); i++) {
        if (group_order[i].frame != canonical[i].frame || group_order[i].record != canonical[i].record)
            group_bad++;
    }
    keep_map("repeated-frame", with_a_group.size(), with_a_group, group_bad, Cost{});

    const KeyMap group_written = with_a_group.set(10, a_key(10, 21));
    long long written_bad = with_a_group.count_at(10) == 3 ? 0 : 1;
    if (group_written.size() != 3 || group_written.count_at(10) != 1 || group_written.find(10)->value != 21)
        written_bad++;
    keep_map("repeated-frame-after-a-write", group_written.size(), group_written, written_bad, Cost{},
             with_a_group.identity().hex());

    std::size_t took = 0;
    const KeyMap group_erased = with_a_group.erase(10, &took);
    long long erased_bad = group_erased.size() == 2 && group_erased.count_at(10) == 0 ? 0 : 1;
    keep_map("repeated-frame-erased", group_erased.size(), group_erased, erased_bad, Cost{},
             with_a_group.identity().hex(), took);

    std::vector<KeyMap> tracks;
    for (std::size_t track = 0; track < 200; track++)
        tracks.push_back(KeyMap::from_a_sequence(the_keys(100), by_frame));
    reset_the_counters();
    for (KeyMap &track : tracks) {
        for (std::size_t key = 0; key < 100; key++)
            track = track.erase(static_cast<mmdm::FrameIndex>(key));
    }
    const Cost sweep = the_counters();
    std::size_t left = 0;
    for (const KeyMap &track : tracks)
        left += track.size();
    keep_map("erase-20000-across-200-tracks", left, KeyMap(), 0, sweep, "-", 20000);
}

//   What a frame reads out of one track, by the definition a linear scan gives it: the first record of the last frame
//   at or before the frame, the first record of the first frame after it, and the track's first record. The scan is
//   the definition; the map's answer is the reading.
struct NearFacts {
    const Keyed *at_or_before = nullptr;
    const Keyed *after = nullptr;
    const Keyed *first = nullptr;
};

NearFacts scanned(const std::vector<Keyed> &canonical, mmdm::FrameIndex frame) {
    NearFacts out;
    for (const Keyed &key : canonical) {
        if (out.first == nullptr)
            out.first = &key;
        if (key.frame <= frame) {
            if (out.at_or_before == nullptr || key.frame > out.at_or_before->frame)
                out.at_or_before = &key;
        } else if (out.after == nullptr) {
            out.after = &key;
        }
    }
    return out;
}

std::string frame_cell(const Keyed *key) { return key == nullptr ? std::string("none") : std::to_string(key->frame); }

std::string value_cell(const Keyed *key) { return key == nullptr ? std::string("none") : std::to_string(key->value); }

void keep_near(const std::string &name, mmdm::FrameIndex frame, const KeyMap &map,
               const std::vector<Keyed> &canonical) {
    const NearFacts scan = scanned(canonical, frame);
    const mmdm::KeyNeighbourhoodOf<Keyed> asked = map.neighbourhood_of(frame);
    long long bad = 0;
    const Keyed *sides[3][2] = {{asked.at_or_before, scan.at_or_before},
                                {asked.after, scan.after},
                                {asked.first, scan.first}};
    for (const auto &side : sides) {
        const Keyed *taken = side[0];
        const Keyed *mirror = side[1];
        if ((taken == nullptr) != (mirror == nullptr)) {
            bad++;
        } else if (taken != nullptr && (taken->frame != mirror->frame || taken->value != mirror->value)) {
            bad++;
        }
    }
    char line[512];
    std::snprintf(line, sizeof(line),
                  "KEYNEAR case=%s frame=%d before=%s after=%s first=%s before_value=%s after_value=%s"
                  " first_value=%s mismatches=%lld cells=9",
                  name.c_str(), static_cast<int>(frame), frame_cell(asked.at_or_before).c_str(),
                  frame_cell(asked.after).c_str(), frame_cell(asked.first).c_str(),
                  value_cell(asked.at_or_before).c_str(), value_cell(asked.after).c_str(),
                  value_cell(asked.first).c_str(), bad);
    g_lines.push_back(line);
}

std::string edge_cell(std::optional<mmdm::FrameIndex> frame) {
    return frame.has_value() ? std::to_string(*frame) : std::string("none");
}

//   The same keys with every record of that frame gone, which is what one delete of that frame takes.
std::vector<Keyed> without_the_frame(const std::vector<Keyed> &mirror, mmdm::FrameIndex frame) {
    std::vector<Keyed> out;
    for (const Keyed &key : mirror) {
        if (key.frame != frame)
            out.push_back(key);
    }
    return out;
}

//   How many of the two edges this map reports differ from the ones a scan over its mirror finds.
long long edges_disagree(const KeyMap &map, const std::vector<Keyed> &mirror) {
    const mmdm::FrameIndex first = mirror.empty() ? -1 : mirror.front().frame;
    const mmdm::FrameIndex last = mirror.empty() ? -1 : mirror.back().frame;
    long long bad = 0;
    if (map.the_first_frame().value_or(-1) != first)
        bad++;
    if (map.the_last_frame().value_or(-1) != last)
        bad++;
    return bad;
}

void keep_edge(const std::string &name, std::optional<mmdm::FrameIndex> first, std::optional<mmdm::FrameIndex> last,
               long long mismatches) {
    char line[512];
    std::snprintf(line, sizeof(line), "KEYEDGE case=%s first=%s last=%s mismatches=%lld cells=4", name.c_str(),
                  edge_cell(first).c_str(), edge_cell(last).c_str(), mismatches);
    g_lines.push_back(line);
}

void keep_walk(const std::string &name, std::size_t keys, long long order_mismatches, std::size_t probes,
               long long near_mismatches) {
    char line[512];
    std::snprintf(line, sizeof(line),
                  "KEYWALK case=%s keys=%zu order_mismatches=%lld probes=%zu near_mismatches=%lld cells=5",
                  name.c_str(), keys, order_mismatches, probes, near_mismatches);
    g_lines.push_back(line);
}

void a_neighbourhood_case(const std::string &name, const std::vector<Keyed> &values,
                          const std::vector<mmdm::FrameIndex> &probes) {
    std::vector<Keyed> canonical = values;
    std::stable_sort(canonical.begin(), canonical.end(), by_frame);
    const KeyMap map = KeyMap::from_a_sequence(values, by_frame);
    for (mmdm::FrameIndex frame : probes)
        keep_near(name, frame, map, canonical);

    //   The other read road: walk the whole track once and let a scan over what came out answer the same question.
    std::vector<Keyed> walked;
    walked.reserve(map.size());
    map.for_each([&walked](const Keyed &key) { walked.push_back(key); });
    long long order_mismatches = walked.size() == canonical.size() ? 0 : 1;
    for (std::size_t i = 0; i < walked.size() && i < canonical.size(); i++) {
        if (walked[i].frame != canonical[i].frame || walked[i].value != canonical[i].value)
            order_mismatches++;
    }
    long long near_mismatches = 0;
    for (mmdm::FrameIndex frame : probes) {
        const NearFacts by_walk = scanned(walked, frame);
        const mmdm::KeyNeighbourhoodOf<Keyed> asked = map.neighbourhood_of(frame);
        const Keyed *sides[3][2] = {{asked.at_or_before, by_walk.at_or_before},
                                    {asked.after, by_walk.after},
                                    {asked.first, by_walk.first}};
        for (const auto &side : sides) {
            const Keyed *taken = side[0];
            const Keyed *mirror = side[1];
            if ((taken == nullptr) != (mirror == nullptr)) {
                near_mismatches++;
            } else if (taken != nullptr && (taken->frame != mirror->frame || taken->value != mirror->value)) {
                near_mismatches++;
            }
        }
    }
    keep_walk(name, walked.size(), order_mismatches, probes.size(), near_mismatches);

    const std::optional<mmdm::FrameIndex> first_frame = map.the_first_frame();
    const std::optional<mmdm::FrameIndex> last_frame = map.the_last_frame();
    long long edge_mismatches = edges_disagree(map, canonical);
    //   The last frame is a cell kept beside the size, so a write is where it can go stale: a key past the last moves
    //   it, taking that key back walks it down to the one below, and so does taking the track's own last key back.
    if (!canonical.empty()) {
        std::vector<Keyed> mirror = canonical;
        const mmdm::FrameIndex past = mirror.back().frame + 1000;
        const KeyMap grown = map.set(past, a_key(past, -1));
        mirror.push_back(a_key(past, -1));
        edge_mismatches += edges_disagree(grown, mirror);
        const KeyMap trimmed = grown.erase(past);
        mirror.pop_back();
        edge_mismatches += edges_disagree(trimmed, mirror);
        edge_mismatches +=
            edges_disagree(trimmed.erase(mirror.back().frame), without_the_frame(mirror, mirror.back().frame));
        edge_mismatches +=
            edges_disagree(trimmed.erase(mirror.front().frame), without_the_frame(mirror, mirror.front().frame));
    }
    keep_edge(name, first_frame, last_frame, edge_mismatches);
}

void the_neighbourhood() {
    a_neighbourhood_case("empty", {}, {0, 5});
    a_neighbourhood_case("one-key", {a_key(5, 50)}, {0, 4, 5, 6, -1});
    std::vector<Keyed> zero_to_31;
    for (mmdm::FrameIndex frame = 0; frame < 32; frame++)
        zero_to_31.push_back(a_key(frame, static_cast<long long>(frame) * 10));
    a_neighbourhood_case("zero-to-31", zero_to_31, {0, 15, 31, 32, -1});
    a_neighbourhood_case("around-a-branch", {a_key(30, 300), a_key(31, 310), a_key(32, 320), a_key(33, 330)},
                         {29, 30, 31, 32, 33, 34});
    a_neighbourhood_case("far-apart", {a_key(0, 1), a_key(1000000, 2)}, {0, 1, 999999, 1000000, 1000001});
    a_neighbourhood_case("repeated-frame",
                         {a_key(5, 50), a_key(10, 101, 1), a_key(10, 103, 3), a_key(10, 109, 9), a_key(20, 200)},
                         {4, 5, 9, 10, 11, 19, 20, 21});
    a_neighbourhood_case("100000-keys", the_keys(100000), {0, 1, 49999, 50000, 99999, 100000});
}

}

int main() {
    the_boundaries();
    the_writes();
    the_key_map();
    the_neighbourhood();
    std::printf("INSTRUMENT version=1 lines=%zu cells=2\n", g_lines.size());
    for (const std::string &line : g_lines)
        std::printf("%s\n", line.c_str());
    return 0;
}
