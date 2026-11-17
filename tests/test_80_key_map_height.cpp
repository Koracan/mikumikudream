//   The frame map's height is a function of the frames it holds, and nothing in its interface says so: the height
//   only shows in what a lookup of a frame the map builds no level for answers, and in the identity two maps of the
//   same records share. Both are judged here, together with the shrink that follows erasing the highest frame.
#include "core/persistent_key_map.h"

#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

namespace {

struct Record {
    mmdm::FrameIndex frame = 0;
    int mark = 0;
};

}

namespace mmdm {

template <> struct VectorElementBytes<Record> {
    static void write(CanonicalBytes &out, const Record &value) {
        out.i64(value.frame);
        out.i64(value.mark);
    }
};

}

namespace {

using Map = mmdm::PersistentKeyMap<Record>;

int g_failures = 0;

void expect(bool held, const char *what) {
    if (held) {
        std::printf("[OK] %s\n", what);
        return;
    }
    std::printf("[RED] %s\n", what);
    g_failures++;
}

Record a_record(mmdm::FrameIndex frame, int mark) { return Record{frame, mark}; }

Map a_map(std::vector<Record> records, bool reversed) {
    std::stable_sort(records.begin(), records.end(),
                     [reversed](const Record &a, const Record &b) { return reversed ? b.frame < a.frame : a.frame < b.frame; });
    return Map::from_a_sequence(records, [](const Record &a, const Record &b) { return a.frame < b.frame; });
}

std::vector<Record> the_samples() {
    return {a_record(0, 1), a_record(2, 2), a_record(31, 3), a_record(100, 4), a_record(1024, 5), a_record(3000, 6)};
}

void judge_identity_is_the_content() {
    const std::vector<Record> forward = the_samples();
    std::vector<Record> backward = forward;
    std::reverse(backward.begin(), backward.end());
    expect(a_map(forward, false).identity() == a_map(backward, true).identity(),
           "the same records written in the two orders are one identity");

    std::vector<Record> fewer = forward;
    fewer.pop_back();
    expect(a_map(forward, false).identity() != a_map(fewer, false).identity(),
           "dropping one record moves the identity");

    std::vector<Record> other = forward;
    other[3].mark = 99;
    expect(a_map(forward, false).identity() != a_map(other, false).identity(),
           "changing one record's own bytes moves the identity");

    expect(a_map({a_record(0, 1)}, false).identity() != a_map({a_record(32, 1)}, false).identity(),
           "one record at frame 0 and the same record at frame 32 are two identities");
}

void judge_a_frame_the_map_does_not_reach() {
    //   Two frames below 32: the map is one leaf, and a frame at or above 32 is a level it never built.
    const Map map = a_map({a_record(0, 1), a_record(2, 2)}, false);
    expect(map.find(34) == nullptr, "frame 34 (the leaf's slot 2, which frame 2 holds) is not found");
    expect(map.count_at(34) == 0, "frame 34 carries no record");
    expect(map.erase(34).size() == map.size(), "erasing frame 34 removes nothing");

    const mmdm::KeyNeighbourhoodOf<Record> at_32 = map.neighbourhood_of(32);
    expect(at_32.at_or_before != nullptr && at_32.at_or_before->frame == 2,
           "frame 32 sits after every record the map holds: what is at or before it is the last one");
    expect(at_32.after == nullptr, "frame 32 has no record after it");
    const mmdm::KeyNeighbourhoodOf<Record> at_33 = map.neighbourhood_of(33);
    expect(at_33.at_or_before != nullptr && at_33.at_or_before->frame == 2,
           "frame 33 is answered the same way");
}

void judge_the_height_falls_with_the_highest_frame() {
    const Map one_level = a_map({a_record(0, 1), a_record(100, 2)}, false).erase(100);
    expect(one_level.identity() == a_map({a_record(0, 1)}, false).identity(),
           "erasing the highest frame leaves the value the same records are built to");

    const Map two_levels = a_map({a_record(0, 1), a_record(1024, 2)}, false).erase(1024);
    expect(two_levels.identity() == a_map({a_record(0, 1)}, false).identity(),
           "two levels fall away at once and the value is still the one those records are");

    const Map held = a_map({a_record(0, 1), a_record(1024, 2)}, false);
    const Map shrunk = held.erase(1024);
    expect(shrunk.find(0) != nullptr && shrunk.find(0)->mark == 1, "the record that stayed is still found");
    expect(shrunk.find(64) == nullptr, "a frame above the height the map fell back to is not found");
    expect(shrunk.find(1024) == nullptr, "the frame that went is not found");
    expect(shrunk.the_first_frame().has_value() && *shrunk.the_first_frame() == 0, "the first frame is the one left");
    expect(shrunk.the_last_frame().has_value() && *shrunk.the_last_frame() == 0, "the last frame is the one left");
    const mmdm::KeyNeighbourhoodOf<Record> far = shrunk.neighbourhood_of(2000);
    expect(far.at_or_before != nullptr && far.at_or_before->frame == 0 && far.after == nullptr,
           "a frame past the whole map sits after everything it holds");

    const Map empty = shrunk.erase(0);
    expect(empty.identity() == Map().identity(), "erasing the last frame lands on the empty value");
    expect(empty.size() == 0 && empty.to_a_sequence().empty(), "the empty value holds nothing");
    expect(!empty.the_first_frame().has_value() && !empty.the_last_frame().has_value(),
           "the empty value answers with no frame");
    expect(empty.find(0) == nullptr && empty.count_at(0) == 0, "the empty value finds nothing");
    expect(empty.erase(0).identity() == empty.identity(), "erasing from the empty value changes nothing");
}

}

int main() {
    judge_identity_is_the_content();
    judge_a_frame_the_map_does_not_reach();
    judge_the_height_falls_with_the_highest_frame();
    if (g_failures != 0) {
        std::printf("[RED] key map height: %d judgement(s) failed\n", g_failures);
        return 1;
    }
    std::printf("[OK] key map height: every judgement held\n");
    return 0;
}
