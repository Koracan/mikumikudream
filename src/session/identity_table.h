#pragma once

#include <string>
#include <vector>

namespace mmdm {

//   The identities this session decides with: one row per identity, and the row says what that identity
//   answers, which places advance it, who reads it, and what makes it stale. The table is the fact -- the
//   reading below is its only copy, and no document holds a second one.
enum class IdentityRow {
    EditVersion,
    ModelEditVersion,
    GestureVersion,
    PoseSerial,
    AssetIdentity,
    BatchIdentity,
    OffscreenDevice,
    ModelIdentity,
    IkGraphSlot,
    FrameCacheEntry,
    SessionSequence,
};

struct IdentityDecl {
    IdentityRow row;
    const char *name;
    //   The one question this identity answers.
    const char *answers;
    //   Every place that moves it, by the symbol that moves it (nullptr-terminated): one entry means one
    //   advancing point, and an empty list means nothing advances it yet.
    const char *const *advanced_by;
    //   Who decides with it (nullptr-terminated).
    const char *const *read_by;
    //   What makes it stale (empty: it never goes stale, it only moves).
    const char *invalidated_by;
    //   Whether a reading of it exists today.
    bool has_a_reading;
};

const std::vector<IdentityDecl> &identity_table();

//   The table as one JSON array: the identities this run decides with, and the count of advancing points
//   each of them declares.
std::string identity_table_json();

}
