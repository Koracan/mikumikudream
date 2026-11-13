#pragma once

#include "core/camera.h"
#include "core/edit_delta.h"
#include "core/merkle.h"
#include "core/physics_profile.h"
#include "core/physics_stepper.h"
#include "eval/ik_constraint_graph.h"
#include "physics/physics_bone_set.h"
#include "session/app_state.h"
#include "session/edit_seam.h"
#include "session/frame_cache.h"
#include "session/frame_cells.h"
#include "session/row_model.h"
#include "operators_next/viewport_scene.h"
#include "session/world_key.h"

#include <array>
#include <map>
#include <memory>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace session {

//   世界是一份资源，不是值：内存里只有这一份，由存储唯一持有。它建在哪把键上、它站在哪一帧是它自己的内部账，
//   别人说不出它站在哪一帧，只问得出"它建在手边这把键上吗"。
struct WorldResource {
    std::unique_ptr<PhysicsStepper> stepper;
    WorldKey built_on;
    //   这一份世界是被导出那一套走出来的（从起始帧带预滚、一帧一帧跑到这里）：键不说路径，于是"它答得了导出
    //   那一问吗"由这一格回答。实时那一套接着它当下这份走，不问这一格。
    bool walked_from_the_start_frame = false;
};

//   诊断读数：重建了几次、快照恢复几次、重放了几帧、这一次是不是命中（世界一步都没走）、走了几步、花了多久。
//   它不是答案的一部分：没有键、没有位置，删掉派生存储里那一份世界，答案的值不变、只是变慢。
struct WorldLedger {
    long long rebuilds = 0;
    long long snapshot_restores = 0;
    long long replayed_frames = 0;
    bool hit = false;
    long long substeps = 0;
    double elapsed_ms = 0.0;
};

//   淘汰序就是可重算性序：越容易重算的越先丢。世界与快照排在最后，而"最后"在这里是"预算一格也不动它"——
//   世界只在它的投影身份变了时由它自己的键换掉。
//   这一份读数的版本：五类的名字与每一类装的是什么，上一版把画面与装配记成一类（"picture_and_assembly"），
//   画面搬去宿主之后那一类只剩装配；这一版多了"算过几份状态"那一格（它从状态答案搬到这里）。
constexpr long long kDerivedLedgerVersion = 3;

enum class DerivedKind : int {
    assembly = 0,
    row_model_and_digests = 1,
    frames_and_records = 2,
    parsed_graphs = 3,
    world_and_snapshot = 4,
};

constexpr int kDerivedKindCount = 5;
//   一格相当宽的默认预算：它管的是"别让一份长编辑把进程吃掉"，不是省着用。
constexpr long long kDefaultDerivedBudgetBytes = 256LL * 1024 * 1024;

const char *derived_kind_name(DerivedKind kind);

//   存储自己的账：每一类此刻占多少字节，以及在预算下丢过几格。字节按资产那一本同一条尺子量：
//   容器算"元素数 × 元素大小"，字符串算自己的字节数，共享所有权的那一份只在持有它的那一处算一次。
struct DerivedLedger {
    std::array<long long, kDerivedKindCount> held{};
    //   淘汰次数：单格的类丢一次算一次，帧缓存与记名按条目算，解析过的图按槽算。
    std::array<long long, kDerivedKindCount> evicted{};
    long long held_total() const;
};

//   从一份资产派生出来的那张图（模型自带的 IK 链）：键是资产自己的身份（盘上那个文件），不是它的地址 ——
//   同一个地址被下一份资产占去时，这张图不该再作答。它不是编辑数据，随资产那一份解析结果一起住在存储里。
struct DerivedGraph {
    std::string asset;
    std::shared_ptr<const IkConstraintGraph> graph;
    std::string text;
};

//   派生存储：派生量只住在这里，一份，由宿主持有。它不是输入的一部分，两份输入既不许持有它，也不许可达它。
//   每一格自己记着"我是按哪一份值算出来的"，于是回答"这一格还答不答得了"不靠任何版本号：键是值的身份。
//   会话拿的是它的一份 const 引用：会话不拥有它、也不能整份换掉它；里面每一格是缓存这件事由 mutable 说 ——
//   存储是这一条路上唯一可变的那一处。
struct DerivedStore {
    //   一份状态与它是按哪几个号算出来的：戳把它读的每一格都说了出来（见 AppStateStamp），
    //   于是"这一份还答不答得了"是一次比较，不另立第二个计数器。
    struct StateSnapshot {
        AppState value;
        AppStateStamp stamp;
        bool holds = false;
        //   这一份状态算过几次：只有真的重算一格才长，读一次不动。它说的是这一份存储算了几次，不是会话
        //   此刻是哪一格，所以它由诊断读数回答，不进状态的答案。
        long long changes = 0;
    };
    //   一份行模型与它是按哪一份值拼出来的：编辑数据的身份、拼它的是哪一份会话（解析过的资产随会话换），
    //   以及拼了几次。这四格合起来就是它的键 —— 那把表读的正是它们。
    struct RowModelSlot {
        RowModel rows;
        bool holds = false;
        Identity edit_version;
        long long value_sequence = 0;
        //   这一份行模型是第几次拼出来的（命中不换号，真拼一次才换）。
        long long cursor = 0;
        //   一次写之后行模型不整份重拼：被写的那一行与它上面那几行自己挪一格，那一格从此就是这一版编辑数据的
        //   答案。拼不了的情形（不是一次键的写、这一笔会改变站着哪几行）留在旧身份上，下一个读者照旧整份拼一遍。
        void the_value_moved_to(const Identity &version, const EditDelta &delta) {
            if (!holds)
                return;
            if (a_key_write_moves_the_rows(rows, delta))
                edit_version = version;
        }
    };
    //   一份模型的产物证据与它是按哪一份值编出来的：编辑数据的身份、编它的是哪一份会话（模型名来自那一次
    //   会话解析过的资产），一格一对。
    struct ProductEvidenceSlot {
        Identity edit_version;
        long long value_sequence = 0;
        EditProductEvidence evidence;
        bool holds = false;
    };
    //   相机摘要：这一对（宽高比、矩阵）交过的那一枚。矩阵由相机与宽高比唯一决定，摘要又只是矩阵的函数，
    //   所以这一对就是它的全部输入 —— 换一台相机或换一对像素，这一格自己就不是答案了。
    struct CameraDigest {
        bool holds = false;
        float aspect = 0.0f;
        CameraViewProjection matrices;
        std::string value;
        const std::string *the_one_for(float wanted_aspect, const CameraViewProjection &wanted) const;
        const std::string &note(float wanted_aspect, const CameraViewProjection &wanted, std::string digest);
    };
    //   一份图的文本是值，解析出来的那一张是派生量：键是那份文本的身份，所以一份新的文本
    //   永远不会读到一张旧图；同一份文本问第二次不解析第二遍。
    struct ParsedGraphSlot {
        Identity identity;
        IkConstraintGraph graph;
        bool holds = false;
    };
    //   一份值的末尾在哪一帧：键是那份值的身份。末尾是派生量，不存进值里，换一份值它就不再是答案。
    struct EndSlot {
        Identity identity;
        FrameIndex frame = 0;
        bool holds = false;
        bool answers(const Identity &key) const { return holds && identity == key; }
        FrameIndex note(const Identity &key, FrameIndex value) {
            identity = key;
            frame = value;
            holds = true;
            return value;
        }
    };
    //   算过的帧，按帧号索引；每一条带着它是在哪个身份下算出来的。
    mutable FrameCache frames;
    //   每一帧上一次真算出来时的记名（身份、姿态水印），按帧号：一条答案与它的键永远在同一处。
    mutable std::map<FrameIndex, TimelineFrameState> records;
    //   会话此刻那一份状态：键是它自己那一枚戳。
    mutable StateSnapshot state;
    //   拼好的行模型：键是编辑数据的身份与那一份会话。
    mutable RowModelSlot row_model;
    //   装配出来的那一份：常驻的缓冲与资产几何。它不是一次问答的答案，而是一份资源：按模型的号（一份工程自己的）
    //   索引，于是换一份工程时要由换人那一处清掉它。
    mutable ViewportAssembly assembly;
    //   每一份模型的产物证据，按下标一格：键是编辑数据的身份、那一份会话与这个下标。
    mutable std::vector<ProductEvidenceSlot> product_evidence;
    //   相机摘要那一格：键是相机矩阵与它按的那一对像素。
    mutable CameraDigest camera_digest;
    //   解析过的图，按文本的身份各一格。
    mutable std::vector<ParsedGraphSlot> parsed_graphs;
    //   从资产派生出来的图，按资产的身份各一格。
    mutable std::vector<DerivedGraph> derived_graphs;
    //   两份末尾各一格：镜头轨那一格按镜头轨叶的身份作答，live 那一格按整份编辑数据的身份作答。
    mutable EndSlot camera_track_end;
    mutable EndSlot live_end;
    //   世界：一份。
    mutable WorldResource world;
    //   世界那一笔账与这一次查询的诊断读数。
    mutable WorldLedger world_ledger;
    //   解析出来的档位：键是文档叶那串名字。它是派生量 —— 一份名字解析出一份物理输入，换一个名字它就不是答案。
    struct ProfileSlot {
        std::string name;
        PhysicsProfile profile;
        bool holds = false;
    };
    mutable ProfileSlot profile;
    //   物理骨集按"约束图叶加物理叶"的哈希备忘：读的时候算，写门不付这笔账。
    mutable std::vector<std::pair<Identity, PhysicsBoneSet>> physical_bone_sets;

    mutable long long budget_bytes = kDefaultDerivedBudgetBytes;
    mutable DerivedLedger ledger;
    //   帧缓存问了几次、答了几次：这两格跨文档累计，命中率是它们除出来的。
    mutable long long frames_asked = 0;
    mutable long long frames_answered = 0;

    const EditProductEvidence *the_product_evidence_for(std::size_t model, const Identity &edit_version,
                                                        long long value_sequence) const;
    void note_the_product_evidence(std::size_t model, const Identity &edit_version, long long value_sequence,
                                   EditProductEvidence evidence) const;

    const IkConstraintGraph *the_graph_parsed_for(const Identity &identity) const;
    void note_the_graph_parsed_for(const Identity &identity, IkConstraintGraph graph) const;

    bool the_state_still_answers(const AppStateStamp &now) const;
    void hold_the_state(const AppStateStamp &now, AppState snapshot) const;
    const AppState &the_held_state() const { return state.value; }

    //   按预算结算一次：超了就照淘汰序丢到不超为止；世界与快照不参与。
    void settle() const;
    void note_a_frame_query(bool answered) const;
    std::string ledger_json() const;
    std::string ledger_text() const;

  private:
    long long held_of(DerivedKind kind) const;
    long long evict_one(DerivedKind kind) const;
    long long drop_one_frame_or_record() const;

    //   行模型是这些格子里唯一按行数长的：它的游标没动就不重量一遍。
    mutable long long row_model_bytes = 0;
    mutable long long row_model_measured_at = -1;
};

}
}
