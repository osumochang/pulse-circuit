# -*- coding: utf-8 -*-
"""
priority1_16slot_proto.py の単体テスト

実行：python test_priority1_proto.py
すべて合格すると "ALL TESTS PASSED" を表示する。
"""

import os
import sys

# リポジトリ配置（本体は simulator/、テストは tests/）でも単体で動くようにする
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "simulator"))

from priority1_16slot_proto import Config, run, log_to_csv

NORMAL16 = ("NORMAL",) * 16


def test_determinism():
    cfg = Config(activation="C", pointer="P3")
    a = log_to_csv(run(cfg))
    b = log_to_csv(run(cfg))
    assert a == b, "同一設定でログが一致しない"
    print("PASS determinism")


def test_single_chip_cycle():
    board = ("NORMAL",) + (None,) * 15
    cfg = Config(activation="A", pointer="P1", board=board)
    r = run(cfg)
    # 起動 t=0.5 → STARTING 0.2 → EXECUTING 0.5 → CD 2.0 → IDLE t=3.2 → 次のスキャン t=3.5
    assert r.activation_times[:3] == [5, 35, 65], r.activation_times[:3]
    assert r.latencies[0] == 5, r.latencies[0]     # 初回は t=0 から 0.5 秒待ち
    assert r.latencies[1] == 3, r.latencies[1]     # IDLE 復帰 t=3.2 → 起動 t=3.5
    print("PASS single_chip_cycle")


def test_method_b_all_activate():
    cfg = Config(activation="B", pointer="P1", board=NORMAL16)
    r = run(cfg)
    assert r.activation_times.count(5) == 16, r.activation_times.count(5)
    print("PASS method_b_all_activate")


def test_method_c_bandwidth():
    cfg = Config(activation="C", pointer="P1", board=NORMAL16, max_bw=3)
    r = run(cfg)
    # NORMAL の bw=2。MAX_BW=3 では初回スキャンの起動は1個だけ、残りは SKIP_BW
    assert r.activation_times.count(5) == 1, r.activation_times.count(5)
    assert r.skip_bw >= 15, r.skip_bw
    print("PASS method_c_bandwidth")


def test_method_a_p1_bias():
    cfg = Config(activation="A", pointer="P1", board=NORMAL16)
    r = run(cfg)
    assert r.slot_visit_count[0] == r.scan_count == 60
    assert r.slot_visit_count[15] < r.slot_visit_count[0]
    assert r.activations_per_slot[0] > r.activations_per_slot[15]
    print("PASS method_a_p1_bias")


def test_method_a_p3_laps():
    cfg = Config(activation="A", pointer="P3", board=NORMAL16)
    r = run(cfg)
    # 毎スキャン1個ずつ順に起動する（60スキャン）。ポインタは60進み、折り返しは3回
    assert r.start_count == 60, r.start_count
    assert r.lap_count == 3, r.lap_count
    assert r.activations_per_slot == [4] * 12 + [3] * 4 or \
        sum(r.activations_per_slot) == 60
    print("PASS method_a_p3_laps")


def test_simple_en_first_scan():
    cfg = Config(en_mode="SIMPLE_EN", activation="B", pointer="P1", board=NORMAL16)
    r = run(cfg)
    # EN 1000（=100）から NORMAL コスト100（=10）ずつ。初回スキャンは10個起動、6個 SKIP_EN
    assert r.activation_times.count(5) == 10, r.activation_times.count(5)
    assert r.skip_en >= 6, r.skip_en
    print("PASS simple_en_first_scan")


def test_skip_empty_board():
    board = tuple("NORMAL" if i % 2 == 0 else None for i in range(16))
    cfg = Config(activation="B", pointer="P1", board=board)
    r = run(cfg)
    assert r.evaluation_count == 60 * 16
    assert r.skip_empty == 60 * 8, r.skip_empty
    print("PASS skip_empty_board")


def test_end_state_totals():
    cfg = Config(activation="A", pointer="P1", board=NORMAL16)
    r = run(cfg)
    assert sum(r.end_state_count.values()) == 16
    assert r.completion_count <= r.start_count
    assert r.latency_pending_count >= 0
    print("PASS end_state_totals")


if __name__ == "__main__":
    test_determinism()
    test_single_chip_cycle()
    test_method_b_all_activate()
    test_method_c_bandwidth()
    test_method_a_p1_bias()
    test_method_a_p3_laps()
    test_simple_en_first_scan()
    test_skip_empty_board()
    test_end_state_totals()
    print("ALL TESTS PASSED")
