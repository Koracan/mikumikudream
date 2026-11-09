# 22: 手里那一张画面与"装载完成"那几格

**What to build:** 票 10 的票面点名、但它没删的七行里有三行属于"手里那一张画面"（`the_picture_is_the_one_in_hand`、`picture_version_`、`assemble_the_view`/`the_view_of_this_call`/`the_view`），它们牵着 `appearance` 读数与 test_192/386/420 的交接计数。这一票把那一族收成一处：画面要么是按值取的派生（一次调用里算、交出去就完），要么是一格带版本的交接，不许两样都在。

**Blocked by:** 10

**Status:** open

- [ ] 量今天：一次调用里 `assemble_the_view` 被叫几次、`the_view_of_this_call` 交出的那一张被谁用、交接计数（`hand_overs`）在哪些判据里被读
- [ ] 收成一处之后，`appearance` 那条读数仍然答得出"这一张是照哪一版装的、还是不是会话此刻那一版"，或者它被删掉并在票里说明"
- [ ] 判据：test_192/386/420 要么原样绿、要么改动被逐条说清
- [ ] 清单与票面同步

## Comments

来源：票 10 的第二框未勾（票面自己那张表还有 7 行在树上）。本票收 3 行（画面那一族）；另 4 行（`the_world_and_the_cursor_text`、`set_named_frame_checks`/`named_frame_checks_`、`the_load_is_finished_`/`finish_the_load`/`check_the_injected_frames`、`apply_world_input_injection` 与环境变量、`hand_the_batch_in`/`handed_batch_`）留给票 10 的第三遍，其中注入那一族与票 379 判的"产物里没有测试注入"是同一件事的两面。
