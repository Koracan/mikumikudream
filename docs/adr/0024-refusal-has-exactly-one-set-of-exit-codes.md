# 0024 refusal has exactly one set of exit codes

**Status:** Accepted (2026-10-03)

A refusal reports the same exit code at every front end, and there is exactly one refusal code.

The four values are:

| code | meaning |
|---|---|
| 0 | it ran, and the judgement was yes |
| 1 | it ran, but the judgement was no, or the script crashed on its own |
| 2 | it was refused: nothing was done |
| 3 | this front end has no such entry |

The set is a property of the **outcome**, not of where the outcome was detected. A refusal raised while parsing, a refusal raised inside the operator after its arguments were already accepted, a refusal because a required parameter is missing, a refusal because an out-of-range combination was asked for, and a refusal because a parameter belongs to a different entry are one event and one code. The distinction that produced two families in the first place — parse-phase versus execution-phase — is what this decision drops.

**This supersedes the paragraph in ADR-0007's second note** that records the two families as a fact and defers them. That paragraph was written honestly as outside that note's reach; the hole it left is this decision. Two consequences follow from the same ruling and are recorded here rather than left for a reader to work out:

- The rejection of an input that was already parsed and is still unusable reports 2 like every other refusal. It is **not** moved into the parse-phase family — it simply stops being classified by phase.
- The control port and the Python console report the same verdict as the command line, and the refusal line is the same line (the note ADR-0007 adds on interface text).

**Refused means nothing was done.** No output directory is created, no file is written, no edit data is touched, no undo entry is pushed. A call that has already done one of those is not a refusal; it is a defect.

**Why now.** Exit codes and argv are public surface the moment the program ships, and operator names and parameters are already a compatibility promise to be managed like a file format (ADR-0007). There are no users yet, so the cost of changing this contract is still only the work of changing it. Once either program has been called from a script, the same change is a break somebody has to be told about. This is the only window in which paying a compatibility cost is cheap.

## Considered Options

- **Keep the two families and only document them.** The cheapest option, and the one ADR-0007's second note already took. It leaves the defect intact: a caller cannot tell "you asked for something impossible" from "the thing you asked for ran and said no" without reading the wording, and the wording is not a contract it may rely on.
- **Collapse to a single non-zero code.** Every failure is 1. It does remove the two families, but it discards the one distinction a machine caller actually needs: refused (nothing happened, retrying is pointless until the request changes) versus ran and judged no (the work happened and the answer was negative).
- **Keep three codes and add a fourth for "could not judge".** That splits 1 into two values that differ only in prose, and a code whose only content is which sentence was printed is a code the caller has to parse text in order to use.
- **Let each front end choose.** The command line gets shell-style codes, the port gets a field in its JSON, the console raises an exception type. Each is idiomatic where it lives, and every caller ends up with one branch per front end — which is the thing being removed.
- **Rule that this applies to the command line only and the port is out of scope.** The port does not exist yet, so this is the last moment at which "out of scope" is still free. Once an external tool has a script against the port, giving it a different contract is a second compatibility promise to honour.

## Consequences

- **Every existing refusal changes value.** Callers that branch on today's codes have to follow. There is no shim: a value that used to mean one thing now means another, and a shim would leave two families in place under new names.
- **A caller can now be written once.** "Did it do anything?" is code 2. "Is there such an entry at all?" is code 3. "Did the work succeed?" is code 0. The same three questions are answered the same way whichever front end produced the answer.
- **Code 3 is the only one allowed to depend on the front end.** That is what keeps the set a single set: the front end's own repertoire is the one thing a caller cannot expect to be portable, so it gets its own value instead of overloading a shared one.
- **A judgement that is "no" must actually have run.** An operator that decides early it cannot answer yes is refusing, not judging, and reports 2. Otherwise the four values stop saying what they claim to say.
- **The window shows the same verdict in its own text but exits with no code.** A window is not a process the caller waits on; what it owes a caller is the line, not the integer.
- **Product semantics: no.** None of the four values changes a byte of a physical product. What changes is the front-end contract — the value a caller reads.

## 补记（2026-10-13）：答案里那一格说「这一跑是拒绝」

上面 Consequences 里那两条 —— 「'Did it do anything?' is code 2」与「判定否必须真的跑过」—— 这条补记把它们落到**实现自己交回来的结论**上：算子答案多一格 `refused`（连同那一句具名理由 `refusal`），它的意思是**这一跑什么都没做**。

为什么需要它：有一类拒绝**只有读了会话才知道做不做得了**（会话动作里帧越界、预览名不在那两个里、导出预览下重置物理、点名一个会话没站着的帧、栈空时撤销）。它们不是解析期判得了的，所以既有的那几个状态都表达不了；今天它们被折进 `ok = false` ⇒ 报 1（Python 面是一个**不带 `exit_code`** 的 `RuntimeError`），而同一件事在旧面是 2。这一格补上的正是那个差。

四个前端读的是**同一份**答案，所以结论只有一处：`exit_code_for()` 现在读状态与答案两样（判定否与拒绝都让 `ok = false`，而它们是 1 与 2 两档）；Python 出口抛的是**既有的**那个「什么都没做」的拒绝类 —— 不新起名字，于是同一个拒绝在两族面上连类名都相同；控制端口的 `refused` 仍然从那个码读出来（它现在读得到那一格了）；窗口那一面本来就把这一次报成 `refused`。

`refused` 只能由**实现**填：它本来就知道自己有没有动过会话。前端不许从措辞里猜（那正是这一条要摘掉的东西），而下层不填那一格的那一跑仍然是 1 —— 判定否与拒绝因此仍然分得开。

今天填这一格的是会话动作那一族（实现把会话命令的答案折成算子答案的那一处）。别的算子在执行期自己点名的失败仍报 1：那是各自的决定，不是这条补记的射程 —— ADR-0007 补记里那笔账因此还挂在原处，直到各自的票去收。
