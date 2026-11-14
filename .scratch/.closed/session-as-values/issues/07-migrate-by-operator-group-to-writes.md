# 07: 按表迁移：按算子组改成 writes

**What to build:** 算子声明那一格从"带哪一半"换成可写面的一组取值（空、只写视图、写编辑数据），报告里印这一组。每组迁完就删掉本组在旧上下文里的入口，旧的读上下文在迁移期内只许缩不许加。

**Blocked by:** 06

**Status:** claimed

- [x] 表里每一组的行数打到 0
- [ ] 不写输入的调用拿不到可写输入：可写那一半由借条直接给 `AppSession &`，`src/` 里 0 处下转、0 处 `const_cast`（白名单见票 24）。原口径“两步 cast 编不过”已作废，见票 24 的 Comments
- [ ] 没有任何下转、`const_cast` 或"顺手改一下"的 helper 存留
- [x] 旧的读上下文类型在迁移结束时零声明者
- [x] 只读这个名字在代码与报告里都不再出现

## Comments

落地（`mig/doors`，并入 main `4f5380f4`）：可写那一份从**继承**改成**包含**——`WritingContext { ReadingContext read; Session &session; }`，声明表两形状 `std::variant<SessionReadingImpl, SessionWritingImpl>`，111 行的声明与调用点全迁。删干净的名字（各 0 命中）：`const_cast<AppSession`、`the_session(ticket)`（原 48 处）、`SessionLibraryDoor`（原 43 处转发）、`SessionAccess`、`InteractionContext`、`readonly`、`writable_session`、`it_still_takes_the_writable_ticket`。窗口那边 43 个会改会话的行搬进 `SessionRows`（`AppSession` 的 `friend`）。

两条**没做到**，都留了去处，所以这一票不结：
1. `OperatorCallEvent::it_may_write` 还在（声明 + 一处赋值 + 缝里那一读）。删了它，窗口的跟上那一半掉 28 条判据（18 条调用的名字见 `writes-checklist.md` 末节）。按票面第 4 条的退路留给**票 10**：那时窗口读的是宿主手上的值，这一格自然消失。
2. 类型级拒绝只落到"可写能力只在 `WritingContext` 上"：直写编不过（`'this' argument to member function 'take_the_edit' has type 'const Session'`），`const_cast` 单独也编不过（`const_cast from 'const Session' to 'session::AppSession &' is not allowed`），但 `static_cast<AppSession &>(const_cast<Session &>(...))` 两步**仍编得过**——因为 `ReadingContext` 还带着一份会话引用。关死它的前提写在 spec 第 63 行：读上下文只含 const 编辑数据、const 视图与派生存储的引用。那是**票 02/03/09** 的事，不在这里。

还有一处偏离，我（领队）认：`WritingContext::session` 是 `Session &` 而不是 `AppSession &`（算子库是链接叶子、`SessionBorrow` 还要给探针会话造上下文、两个器械用假会话），于是留下 6 处 `static_cast<AppSession &>`（声明表分发 1、handles/properties 2、open_session/set_profile 2、derived_store_budget 1）。48 处下转降到 6 处，且都在"可写那一半已经拿到手"之后。
