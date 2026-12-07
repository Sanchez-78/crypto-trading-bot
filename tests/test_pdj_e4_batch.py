"""E4.4b batch attribution (Codex E4 round 4): each MainPID DB write confirms at most one journal deletion."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "research"))
import pdj_e4 as e4  # noqa: E402
import pdj_dbwatch as dw  # noqa: E402

MAIN, D = 100, "/data"
NAMES = {(D, "closes.sqlite"): "closes"}
J = e4.FAN_CREATE | e4.FAN_DELETE | dw.FAN_MODIFY


def run(batches):
    state = {"closes": e4.new_journal_state()}
    writers, foreign, problems = {}, [], []
    for b in batches:
        e4.process_batch(state, b, NAMES, MAIN, writers, foreign, problems)
    return state["closes"], foreign, problems


def test_two_deletions_one_write_leaves_one_ambiguous():
    st, _f, _p = run([[(e4.FAN_CREATE, MAIN, D, "closes.sqlite-journal"), (dw.FAN_MODIFY, MAIN, D, "closes.sqlite"),
                       (e4.FAN_DELETE, MAIN, D, "closes.sqlite-journal"),
                       (e4.FAN_CREATE, MAIN, D, "closes.sqlite-journal"),
                       (e4.FAN_DELETE, MAIN, D, "closes.sqlite-journal")]])
    assert (st["confirmed"], st["ambiguous"]) == (1, 1)


def test_merged_commit_is_one_confirmed_cycle():
    st, _f, _p = run([[(J, MAIN, D, "closes.sqlite-journal"), (dw.FAN_MODIFY, MAIN, D, "closes.sqlite")]])
    assert (st["confirmed"], st["ambiguous"], st["open"]) == (1, 0, False)


def test_write_while_open_carries_to_the_next_batch_once():
    st, _f, _p = run([[(e4.FAN_CREATE, MAIN, D, "closes.sqlite-journal"), (dw.FAN_MODIFY, MAIN, D, "closes.sqlite")],
                      [(e4.FAN_DELETE, MAIN, D, "closes.sqlite-journal")],
                      [(e4.FAN_CREATE, MAIN, D, "closes.sqlite-journal")],
                      [(e4.FAN_DELETE, MAIN, D, "closes.sqlite-journal")]])
    assert (st["confirmed"], st["ambiguous"]) == (1, 1)


def test_foreign_modify_and_out_of_order():
    st, foreign, _p = run([[(dw.FAN_MODIFY, 7, D, "closes.sqlite"), (e4.FAN_DELETE, MAIN, D, "closes.sqlite-journal")]])
    assert foreign and foreign[0]["pid"] == 7 and st["out_of_order"] == 1


def test_deletion_by_other_pid_is_not_confirmed():
    st, _f, _p = run([[(J, 7, D, "closes.sqlite-journal"), (dw.FAN_MODIFY, MAIN, D, "closes.sqlite")]])
    assert (st["confirmed"], st["ambiguous"], st["journal_by_other_pid"]) == (0, 1, 1)
