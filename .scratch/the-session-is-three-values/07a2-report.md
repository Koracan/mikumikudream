# 07a2 报告：装载器的另一半（open_motion / open_camera）

分支 `stageii/07a2-the-other-loaders`，基线 `1ea733ca`。一个提交：两条算子、VMD 那一族读取、第十四个探针、进度表与这份报告。最终 sha 见回报。

## 一、两条的签名与答案

新实现在 `src/operators_next/loaders_family.cpp`（装载器那一族本来就是这一族的家，钩子仍是 `register_the_loaders_family()`）。两条都是四形参那种（纯：不收 `State &`）：

```cpp
AnswerWith<EditData> the_motion_this_call_names(const Params &, const EditData &, const session::View &,
                                                const session::EditStack &);
AnswerWith<EditData> the_camera_track_this_call_names(const Params &, const EditData &, const session::View &,
                                                      const session::EditStack &);
```

注册成 `open_motion` / `open_camera`，两条都 `Visible`、`AnswerShape::Text`、一个必填的 `path`（Text），参数表与旧树逐字相同（`src/operators/session_decls.cpp:263-298` 的 help 与 summary 原样搬过来）。

答案的形状一样：`reading.shape = Text`、一句英文散文、`log` 一行；载荷只有一格 `edit()`。三句散文各自说什么：

- `open_motion`：模型的位置、身份与记录里那一条引用；`start..end`（`end + 1` 帧，"the end frame is the LIVE range"）；落在这一份模型上的骨键 / 形态键数；文件里那几把相机键**没有**装（相机轨归场景，这条门不碰它）；其余模型保持自己的动作。
- `open_camera`：落在**场景**上的相机键数、它现在覆盖的 `start..end`；这一格里没有一个模型被碰、每一份都保住自己的动作；文件里的骨键与形态键**没有**装（那两条的门是 `open_motion`）。
- 两句都以同一句收尾：这一笔只写了编辑数据，工程路径与存盘点、视图与撤销史都是这一跑原来那一份（`kTheCellsTheseLoadersLeftAlone`）。

拒绝时答案交回**进来时那一份值**（`keep_the_document`）：写面是类型说了算，落地跳不过答案写过的格子，所以"拒绝且什么都不改"的唯一写法是把原值原样交回。探针第 16、18、20、22 步就是这条的读数（四次拒绝，四次 `same=yes`）。

## 二、写面与纯度

```cpp
static_assert(writes_of_the_implementation<decltype(&the_motion_this_call_names)> == Writes{true, false, false});
static_assert(writes_of_the_implementation<decltype(&the_camera_track_this_call_names)> == Writes{true, false, false});

static_assert(!touches_the_state_of_the_implementation<decltype(&the_motion_this_call_names)>);
static_assert(!touches_the_state_of_the_implementation<decltype(&the_camera_track_this_call_names)>);
```

两条都纯：读盘与解析只改代价，不改答案——把派生存储删掉，同一份 VMD 装出来的身份逐字相同（资产格与行模型都是这样一路过来的）。探针从注册表读出的两行：

```
face name=open_motion document=yes view=no history=no
face name=open_camera document=yes view=no history=no
```

**两格 `State` 一格都不碰，而且旧树也不是那样。** 这一条先查过再写：旧树的存盘点只有三处写者——`app_session_load.cpp:141`（空会话）、`:197`（读工程）、`:577`（存工程），`do_open_motion` / `do_open_camera` 都不在其中；`project_path()` 同理。所以票面那条前提成立，新层这两条照旧纯。

## 三、解析的路：`motion_files.h` 那一族

票面要求"VMD 那份若没有，就照同一形状加一个，别抄第二份"。于是新增 `src/operators_next/motion_files.h/.cpp`，形状与 `model_files.h` 逐条对应：

```cpp
struct MotionFileRead {          // 一个文件的两半：模型拿的骨/形态/控制器键，场景拿的相机轨
    Motion motion;
    Motion camera;
    std::string problem;         // 读不通时的那一句；读不通就没有任何一半
};
MotionFileRead the_halves_a_motion_file_holds(const std::string &path, const ModelAsset *asset);
```

两条调用点各填自己知道的那几格：

- `open_motion` 传的是 `the_asset_of(edit, standing.index)`——**存储的资产格**里那一份（与 `add_model`/`open_project` 同一条路：`asset_key_of` + `assets.asset_for` 的缓存，不是第二次解析），于是文件的轨按这份值的骨架对账；
- `open_camera` 传空——相机键不属于任何模型，这一条必须在 0 份模型的场景里也能成，旧树也是拿一份空的 `ModelAsset` 读的。

这一族的第二个作用是把"读不通"这件事的写法收成一处：两个调用点都只判 `!read.problem.empty()`，句子由各自那条算子拼（`opening motion '…' failed:` / `opening the camera track of '…' failed:`），后面接同一句 `kTheFileWasNotRead`。

## 四、末尾那三个数（07c1 那条路况，这里也踩到了）

**装动作会动文档的末尾**，而末尾不是一个数。我这一版的做法（与 07c1 的 `values.h` 那一份是同一个事实，位置不同，合并时该并成一处）：

- `the_project_with_its_ends(value, end_record, end_live)`：本文件原来就有的那个两格写入（07a 写的，第 131-138 行）；
- 新增 `the_document_with_the_ends_its_keys_reach(edit)`（第 141-151 行）：把末尾当**一个事实**写，三个数一起——
  `timeline.pinned_end = pinned ? end : start`、`end_record = pinned ? pinned_end : live`、`end_live = live`，其中 `live = the_live_end_of(edit)`。
- 三个写者都走它：`open_motion`、`open_camera`、`open_project` 的尾巴；`the_empty_session_of` 也改走它（原来那三行特例算术删掉，于是"末尾怎么写"只有一处）。

这一处不是顺手改的，是这一票的判据逼出来的，两次红都贴在这里：

```
# 第一版：只有 open_motion 写动作那一格
step=11 motion-loaders when=round-trip identity=e2671a6a768693ae2d6797acb537c7260f79a04758febcb586555a534b8b1792 same=no models=1 bone_keys=2

# 把三个数一起写之后（先看组件身份，DEBUG 那两行是临时的，已删）
DEBUG before model=580787071abd57a3 motion=f7e4677bf89d16ea record=d4350a7358428caa project=3f1b44d1406536c1 camera=d6c43657f23b72a6
DEBUG after  model=580787071abd57a3 motion=f7e4677bf89d16ea record=d4350a7358428caa project=e4d6adf1952e3111 camera=d6c43657f23b72a6
```

第一版里模型、动作、记录、相机轨四个身份都相同，只有 `project` 不同——两个数都写对了，差的那一格是**时间轴自己那一格**：`open_project` 读的时候把"钉住的那一帧"写成`键够到的末尾`（未钉住的文档也一样），而一份从 `new_project` 出生的文档那一格是起点。所以同一份文档存出去再读回来身份不同。修法是第四节那条断言的读侧：

```cpp
//  src/operators_next/loaders_family.cpp:253-256（open_project 的尾巴）
const ProjectValue pinned_end_the_file_names = the_project_with_the_timeline(
    value.project(),
    TimelineValue(start, kTimelineFPS, pinned, pinned ? static_cast<FrameIndex>(doc.end_record) : start));
value = the_document_with_the_ends_its_keys_reach(write_the_project(value, pinned_end_the_file_names, nullptr));
```

也就是：**没钉住的文档，"钉住的那一帧"那一格写起点**——空会话（`the_empty_session_of`）本来就是这个拼法，于是 0 份键的文档与有键的文档、从文件来的与从 `new_project` 来的，落成同一种拼法。修完之后 `same=yes`（第六节第 3 行），而且 07a 的 `opened-session-cells`、`project-round-trip`、`pinned-round-trip` 与 07b1 的 `scene when=round-trip` 四行读数一个都没变。

**合并时要核对的一处**：07c1 在把同一个事实写进 `src/operators_next/values.h`（它叫 `the_project_with_its_ends`，并正在把它推广到每一条会动末尾的写者：07b2 的键写、`add_model`/`delete_model`）。我这一票用的是本文件里那两行（`the_project_with_its_ends` 在第 133 行、`the_document_with_the_ends_its_keys_reach` 在第 143 行），写的三个数与它那一份是同一件事：钉住的那一帧、站着的末尾、键够到的末尾。

合并的次序是先等 07c1 落地，再并 `main`，然后：

- 把末尾这件事收进 `values.h` 那一份（它会是被更多写者用的那一份），删掉本文件里这一份私有写法；
- 两份语义若有差（我这一份未钉住时把"钉住的那一帧"写成起点；它那一份若写的是键够到的末尾），**不折中**：把差的那一格算清，选一个对的，并在报告里写清为什么另一个错。为什么错的那一半在这里：`end_record` 与 `end_live` 是文件里那两格，未钉住时它们相等；"钉住的那一帧"在未钉住时不是一个关于这份文档的事实，把它写成键够到的末尾就会让同一份文档在"存过盘"与"没存过盘"之间换身份（第 4 节那两次红就是这一格）；
- 合并之后再跑一遍这一票的两条判据：装动作 → 存盘 → 打开身份逐字相同、`end_frame` 0 → 60，确认统一之后仍然绿。

顺带一条**为什么往返能过**（这一票唯一值得写下来的推理）：模型记录的身份**不含** `reference` 与 `motion_source`（`src/core/edit_data.cpp:44-51`：`source_path` 才是事实，另外两条是同一个路径的两种拼法，写进哈希会让同一份工程换个目录就换一个身份）。所以 `open_motion` 把 `motion_source` 写成调用点名的那一条（与旧树一致，不改成绝对路径）也能过文件；模型自己的 `source_path` 是资产键那把绝对路径，存盘写相对引用、读盘解析回同一个绝对值。动作本身（骨/形态轨、`file_record`、`raw_name_field`、`raw_interpolation`）在工程文件里逐格写下来又读回来，于是身份逐字相同。

## 五、与旧树的几处不同（每处都有据）

1. **成功那一句英文散文按新层的形状重写。** 旧树那句的尾巴有两样东西在这一层没有家：`start_frame_hint`（预览模式那一格，属于运行现场）与 `carrier_verdict_clause`（装载那一刻的自证）。后者按规格是**故意死掉的**——"装载那一刻的自证随它守的那份承诺一起消失"（`spec.md` 一处）。数字与事实一个没丢：模型位置/身份/引用、`start..end`（末帧是键够到的那个）、骨键与形态键数、没装的相机键数、其余模型各保自己的动作。
2. **`open_motion` 没有"点不出文件就弹框"那一路。** 旧树的空路径走文件对话框（`app_session_load.cpp:477-485`）；新层没有对话框，空路径按名拒绝，文案与 `add_model` 同一副骨架（"this call names no path, and a motion is read from a file - name one"）。前端搬家时对话框归前端（与 07b1 第 4 条同一条）。
3. **"没有当前模型"那一句里 `this one is a NAMED REFUSAL` 四个词去掉。** 这一层每一次拒绝都是按名的，留着那句话是在解释一个不存在的区别；其余逐字照旧树。
4. **`the model N of this session has no asset this session parsed` 里的 "session" 改说 "scene"/"this run"。** 与 07b1、07b2 同一处改动、同一个理由：这两条算子收不到会话，它手里只有编辑数据与存储。
5. **票面点的"VMD 里没有这个模型的动作"这一句，旧树里没有。** 旧树对一份没有动作的 VMD 只有一条拒绝，在读者那一侧：`src/io/vmd_reader.cpp:663` 的 `"the motion has no bone, morph or camera tracks at all"`。它照旧作为 `failed:` 后面那一句出现（探针的反证里，一个不是 VMD 的文件走的是同一形状的 `"not a VMD file: the 30 byte signature is not 'Vocaloid Motion Data ...'"`）。
6. **`open_camera` 装一份没有相机轨的 VMD 会把场景的轨清空。** 这是旧树的行为（`timeline.cpp:756-762` 无条件写轨、源清空），这一票照旧；它不在这一票的判据里，写在这里免得下一个人当成回归。
7. **两份答案都不再提"窗口那一侧该重读了"**（旧树 `note_the_generation_moved()`）：那是宿主/前端的事，不在三份值里。

## 六、器械：第十四个探针 `probe_the_motion_loaders`

自己一台 `SessionHost`：`new_project` → `add_model(assets/fixtures/chain-hang.pmx)` → 用自己的视图写者把选择站到这一份模型上（`add_model` 不挪当前模型，那是视图的格子；器械复用既有的 `instrument_stand_on_the_first_model`），然后按票面四件事走。只用仓库追踪的两份资产（`chain-hang.pmx`、`chain-hang.vmd`、`camera-only.vmd`）。

```
probe=motion-loaders host=new view_identity=16b2295689d3558f2811514e93ee9ee514c6b372f6038cfd519794229086d633 edit_identity=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 history_cell=dd3072a728a3c819c6347a126b3c87d5d9b8388820a3d8daf8cfdc0773b6d511 models=0 depth=0 cursor=0
face name=open_motion document=yes view=no history=no
face name=open_camera document=yes view=no history=no
step=9 motion-loaders when=open_motion ok=yes edit_before=d501da07dfa3e6b00bed555ae60e66fd69749d91e3b79ef396ceaaac1ba68c4d edit_after=e0cf0fb3369b754ae8387971223bbe61aa536c596f86baf81ac7af900ed4a711 view_still=yes history_still=yes rows_total_before=18 rows_total_after=18 keyed_rows_before=0 keyed_rows_after=3 bone_keys=2 morph_keys=0 has_motion=yes end_frame_before=0 end_frame_after=60
step=12 motion-loaders when=round-trip identity=e0cf0fb3369b754ae8387971223bbe61aa536c596f86baf81ac7af900ed4a711 same=yes models=1 bone_keys=2
step=14 motion-loaders when=open_camera ok=yes camera_keys_before=0 camera_keys_after=3 edit_before=e0cf0fb3369b754ae8387971223bbe61aa536c596f86baf81ac7af900ed4a711 edit_after=e0c51f37f1041e94527fa4eb8afc7b6995536bab13dcd462c91653a67a14b258 model_bone_keys=2
step=16 motion-loaders when=refused name=open_motion path=build/tmp/07a2/no-such-motion.vmd refused=yes same=yes says=yes
step=18 motion-loaders when=refused name=open_motion path=build/tmp/07a2/not-a-vmd.vmd refused=yes same=yes says=yes
step=20 motion-loaders when=refused name=open_camera path=build/tmp/07a2/no-such-motion.vmd refused=yes same=yes says=yes
step=22 motion-loaders when=refused name=open_camera path=build/tmp/07a2/not-a-vmd.vmd refused=yes same=yes says=yes
step=23 motion-loaders when=cleaned project=build/tmp/07a2/motion.mmdm not_a_vmd=build/tmp/07a2/not-a-vmd.vmd gone=yes
probe=motion-loaders done steps=23 failures=0
instrument done steps=253 failures=0
```

读法，逐条对票面那四件事：

- **第 1 件（装动作）**：编辑数据身份 `d501da07…` → `e0cf0fb3…`；视图与编辑史的身份**逐字不动**（`view_still=yes history_still=yes`）；`row_model` 的 `rows_total` 18 → 18（行是骨架与形态拼出来的，装动作不增行），**带键的行 0 → 3**（模型那一行加上文件里那两条骨轨）；`bone_keys=2`（`chain-hang.vmd` 只带骨键，`morph_keys=0`，这句话照实贴）；`state` 的 `has_motion` 由 no 变 yes、`end_frame` 由 0 变 60——**末尾真的跟着键走了**。
- **第 2 件（存盘 → 打开）**：同一份值写成 `build/tmp/07a2/motion.mmdm` 再读回来，身份与存盘前**逐字相同**（`same=yes`，`bone_keys=2` 也相同）。这是"动作穿过了文件"的读数，也是第四节那三个数的验收。
- **第 3 件（相机轨）**：`open_camera` 之后场景的相机键 0 → 3，身份由 `e0cf0fb3…` 变 `e0c51f37…`，而那一份模型的骨键还是 2 —— "相机轨归场景，模型一格没动"。
- **第 4 件（两条按名拒绝）**：一个不存在的路径与一个探针自己写出来的、不是 VMD 的文件，两条算子各拒一次，四次拒绝之后编辑数据身份与拒绝之前逐字相同（`same=yes`）；不是 VMD 那两次的句子里就带着 `not a VMD file`（`says=yes`）。临时文件在这一段结束时删掉（`gone=yes`）。

探针不清派生存储的任何一格：资产缓存与行模型那一格本来就是按（编辑数据身份、资产格）作键的缓存，它读的两个数（`rows_total`/`keyed_rows`）都是相对自己那一步的前后差值。

## 七、注释（逐条理由）

新增的注释只有八处，每一处都是"从这一行看不出为什么必须这样"：

1. `the_document_with_the_ends_its_keys_reach` 上四行：说清末尾是**一个事实写三遍**，以及"键动了而末尾没动"的代价（存出去就成了另一份文档）。第四节的两次红就是这条注释的来源。
2. `open_project` 尾巴那三行：说清文件先给钉住的那一帧、末尾再跟键走——两件事的先后从代码里看不出。
3. `kTheCellsTheseLoadersLeftAlone` 上两行：说清这一句为什么两条答案都带（否则下一个人会以为装动作顺手改了存盘点）。
4. `kTheFileWasNotRead` 上两行：说清"拒绝发生在写之前"，所以句子里敢说"一个字节都没动"。
5. `the_motion_this_call_names` 上三行：说清资产是存储里那一份，以及文件的轨按哪个骨架对账。
6. `the_camera_track_this_call_names` 上两行：说清为什么不传模型（相机键不属于任何模型，0 份模型的场景也要能成）。
7. 两条 `static_assert` 的纯度那两行上：与其余八族同一句话、同一条理由。
8. 器械两处：`the_rows_holding_a_key` 为什么从答案自己的文本里数（不另存一份行），探针开头为什么自己写一格视图、为什么按差值判。

没有一处引用票号或文档。

## 八、动了哪几个文件（共享文件逐行理由）

- `src/operators_next/motion_files.h`（新，23 行）、`src/operators_next/motion_files.cpp`（新，21 行）：第三节那条唯一的读取路。
- **热点文件 `src/operators_next/loaders_family.cpp`**（377 → 538 行），非动不可，逐块列：
  1. include：`+core/model_asset.h`（`ModelAsset` 现在按名字出现：那一条拒绝与 `the_halves_a_motion_file_holds` 的第二形参）、`+operators_next/derived_store.h`（`the_asset_of`）、`+operators_next/motion_files.h`；没有删任何一行 include；
  2. `the_document_with_the_ends_its_keys_reach` 新增（第四节）；
  3. `the_empty_session_of` 的尾巴三行换成一次调用（同一件事只剩一处）；
  4. `the_document_a_project_file_holds` 的尾巴三行换成两段（第四节，钉住那一帧的读侧）；
  5. 两条实现 + 两条常量（第一节），两条 `static_assert`（写面）+ 两条（纯度）与一段两行注释（第二节）；
  6. `register_the_loaders_family()` 里两条注册（参数表与 summary 逐字照旧树的声明）。
- `tests/the_shadow_tree_runs.cpp`（1780 → 1956 行）：只增不删——一个探针函数、一个读 `key_frames` 的小帮手、`main` 里两行（`std::array<Probe, 13>` 与 `probe_the_motion_loaders(probes[12])`）。本文件超了 1500 行的硬上限：基线上它已是 1780 行，这一票之后是 1956 行。把器械拆到符合上限已排成一张独立的票，等 07c1 / 06b / 07c2 这几棵在飞的树落地之后做；这一票不动它。
- `.scratch/the-session-is-three-values/progress.md`（59 → 61、14 → 12，去掉"装载器的另一半"那一行）与本报告。

`values.h`、`reading_text.h`、`derived_store.h`、`answer.h` 一行都没动。旧树一行未动（第九节第 4 行）。新层里没有 `next` 后缀的类型或函数名，没有兼容口，没有 TODO 与欠账注释，字符串字面量全英文，CJK 一个字都没有加。

## 九、验收

| # | 命令 | 读数 |
| --- | --- | --- |
| 1 | `mise run build` | exit 0；新增/改动的四份 TU（`loaders_family.cpp`、`motion_files.cpp`、器械）重编后 `warning:` 行 **0** 条（日志里那两行 `warning` 是 Qt 的私有模块提示，基线就有） |
| 1 | `mise run lint` | exit 0（`source_hygiene.py --all`） |
| 2 | 两条注册 + 写面两条 `static_assert` + 纯度两条 | 第一、二节；器械 `face name=open_motion` / `face name=open_camera` 两行 |
| 3 | `./build/shadow_tree_runs.exe`（**本工作树根**，树上没有 `.dsh/`） | exit 0，`probe=motion-loaders done steps=23 failures=0`，`instrument done steps=253 failures=0`；十三台探针全绿，读数见第六节 |
| 4 | `git diff --numstat 1ea733ca -- src/session src/gui src/cli src/operators src/core src/control` | 零行（旧树一行未动） |
| 4 | `./build/mmdm.exe --api-json` | 73 条 |
| 4 | `sha256sum build/mmdm.exe build/mmdm_gui.exe` | `bea4586bd8aec77aa1d4040c2e1d00a5d59a5e70f16169b4d9e2be6fc0006859` 与 `d73c62a1684e703a5e879048551c34b20219d80f69fd48665eaf2a3df3c9fde9`：与基线逐字相同（两个 exe 这一票没有被重链） |
| 5 | `mise run test --tier fast --no-build -j 4` | `passed 134, failed 0, errored 0, skipped 0`，exit 0，`dirty=yes`、`stale=no`、exe 的 sha256 与第 4 条同一条 |
| 6 | 本文件与 `progress.md` | 61 / 12 |

## 十、下一票接点

- **06（视图写）**：`open_motion` 要"当前模型"这一格，而 `add_model` 不挪它——前端搬家之后，"装完动作选择站在哪"仍是视图那一侧的规则；探针用器械自己的一格视图写着绕过了它。
- **07c1（末尾与相机键）**：第四节那条 `the_document_with_the_ends_its_keys_reach` 与它 `values.h` 里的那一份是同一个事实，合并时并成一处；`camera_set_key` 应当也走它（三个数一起写），那一条的判据与这一票的第 2 件是同一副。
- **07c2（手势与相机编辑）**：`edit_camera` / `camera_set_key` 与本族的 `open_camera` 共用 `CameraTrackWrite`，但前者写单键、后者换整条轨（源写 `camera(<路径>)`），两者不重叠。
- **10/11（前端搬家与接口表）**：两条的参数表与旧树逐字相同（只有 `path`）；前面搬过来的 `session_decls.cpp` 里那两条的 summary/help 现在有两份（旧树与新层各一份），旧层删掉时一起消失。
- **08（史）**：这两条都不写史；一步一层由宿主那个监听者按 `writes.document` 推，被拒的两次交回原值，检查点因此不压。
