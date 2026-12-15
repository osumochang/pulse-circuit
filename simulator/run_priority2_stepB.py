# -*- coding: utf-8 -*-
"""
PULSE//CIRCUIT 優先2 Step B：帯域コストと MAX_BW の検証

仕様：docs/specification/SPEC_PRIORITY2_STEPB_20261216.md
固定条件：C×P3、評価間隔0.2秒、30.0秒

段階実行（1-B は 1-A の有望条件に絞るため、段階ごとに実行する）：
  python run_priority2_stepB.py b1-1a                 # MAX_BW 2/3/4/6、EN無制限
  python run_priority2_stepB.py b1-1b 3 4             # 有望な MAX_BW、簡易EN
  python run_priority2_stepB.py b2-1a 4               # MAX_BW=4 で帯域コスト比5パターン、EN無制限
  python run_priority2_stepB.py b2-1b 4 CURRENT FLAT  # 有望パターン、簡易EN

出力：標準出力に表、stepB_summary.csv に追記
"""

import csv
import os
import statistics
import sys

from priority1_16slot_proto import Config, run

BOARDS = {
    "B1": ("NORMAL", None) * 8,
    "B2": ("HEAVY",) * 4 + ("NORMAL",) * 6 + ("LIGHT",) * 6,
    "B3": ("HEAVY", "NORMAL", "LIGHT", None) * 4,
    "HEAVY_HEAVY": ("HEAVY", "HEAVY", "HEAVY", "NORMAL") * 4,
    "LIGHT_HEAVY": ("LIGHT", "LIGHT", "LIGHT", "NORMAL") * 4,
}

BW_PATTERNS = {
    "CURRENT_1_2_3": {"LIGHT": 1, "NORMAL": 2, "HEAVY": 3},
    "FLAT_1_1_2": {"LIGHT": 1, "NORMAL": 1, "HEAVY": 2},
    "NORMAL_LIGHT_1_1_3": {"LIGHT": 1, "NORMAL": 1, "HEAVY": 3},
    "HEAVY_LIGHT_1_2_2": {"LIGHT": 1, "NORMAL": 2, "HEAVY": 2},
    "HEAVY_HEAVY_1_2_4": {"LIGHT": 1, "NORMAL": 2, "HEAVY": 4},
}

EN_COSTS = {"LIGHT": 50, "NORMAL": 100, "HEAVY": 150}   # 5/10/15（0.1単位）
KINDS = ("LIGHT", "NORMAL", "HEAVY")


def run_one(stage, board_name, board, max_bw, pattern_name, bw_costs, en_mode):
    cfg = Config(
        en_mode=en_mode,
        activation="C",
        pointer="P3",
        scan_interval_ticks=2,
        max_bw=max_bw,
        board=board,
        en_costs=EN_COSTS if en_mode == "SIMPLE_EN" else None,
        en_regen_per_tick=8,
        bw_costs=bw_costs,
    )
    res = run(cfg)

    act = {k: 0 for k in KINDS}
    zero = {k: 0 for k in KINDS}
    chips = {k: 0 for k in KINDS}
    for i, kind in enumerate(board):
        if kind is None:
            continue
        chips[kind] += 1
        act[kind] += res.activations_per_slot[i]
        if res.activations_per_slot[i] == 0:
            zero[kind] += 1
    total_act = sum(act.values())
    bw_rate = res.bw_used_total / (max_bw * res.scan_count)
    lat_med = ("%.2f" % (statistics.median(res.latencies) / 10.0)
               if res.latencies else "")

    return {
        "stage": stage,
        "board": board_name,
        "max_bw": max_bw,
        "bw_pattern": pattern_name,
        "en_mode": "1-A" if en_mode == "UNLIMITED" else "1-B",
        "total_activations": total_act,
        "act_LIGHT": act["LIGHT"], "act_NORMAL": act["NORMAL"], "act_HEAVY": act["HEAVY"],
        "share_LIGHT": "%.3f" % (act["LIGHT"] / total_act) if total_act else "",
        "share_NORMAL": "%.3f" % (act["NORMAL"] / total_act) if total_act else "",
        "share_HEAVY": "%.3f" % (act["HEAVY"] / total_act) if total_act else "",
        "zero_LIGHT": "%d/%d" % (zero["LIGHT"], chips["LIGHT"]),
        "zero_NORMAL": "%d/%d" % (zero["NORMAL"], chips["NORMAL"]),
        "zero_HEAVY": "%d/%d" % (zero["HEAVY"], chips["HEAVY"]),
        "active_avg": "%.2f" % (sum(res.active_samples) / len(res.active_samples)),
        "active_max": max(res.active_samples),
        "bw_used_total": res.bw_used_total,
        "bw_usage_rate": "%.3f" % bw_rate,
        "bw_unused_rate": "%.3f" % (1 - bw_rate),
        "skip_en": res.skip_en,
        "skip_bw": res.skip_bw,
        "skip_total": res.skip_en + res.skip_bw,
        "latency_median_s": lat_med,
        "latency_cancelled": res.latency_cancelled_count,
        "slot_activations": "/".join(str(x) for x in res.activations_per_slot),
    }


def emit(rows):
    print("| 段階 | ボード | MAX_BW | 帯域 | EN | 総起動 | 起動 L/N/H | ゼロ L/N/H | 同時実行 平均/最大 | 帯域使用率 | SKIP_EN | SKIP_BW | 合計不可 |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        print("| %s | %s | %d | %s | %s | %d | %d/%d/%d | %s/%s/%s | %s/%d | %s | %d | %d | %d |" % (
            r["stage"], r["board"], r["max_bw"], r["bw_pattern"], r["en_mode"],
            r["total_activations"], r["act_LIGHT"], r["act_NORMAL"], r["act_HEAVY"],
            r["zero_LIGHT"], r["zero_NORMAL"], r["zero_HEAVY"],
            r["active_avg"], r["active_max"], r["bw_usage_rate"],
            r["skip_en"], r["skip_bw"], r["skip_total"]))
    path = "stepB_summary.csv"
    exists = os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        if not exists:
            w.writeheader()
        w.writerows(rows)
    print("\n%s appended (%d rows)" % (path, len(rows)))


def main():
    stage = sys.argv[1]
    rows = []
    if stage == "b1-1a":
        for max_bw in (2, 3, 4, 6):
            for bn, board in BOARDS.items():
                rows.append(run_one("B-1", bn, board, max_bw,
                                    "CURRENT_1_2_3", BW_PATTERNS["CURRENT_1_2_3"],
                                    "UNLIMITED"))
    elif stage == "b1-1b":
        for max_bw in [int(x) for x in sys.argv[2:]]:
            for bn, board in BOARDS.items():
                rows.append(run_one("B-1", bn, board, max_bw,
                                    "CURRENT_1_2_3", BW_PATTERNS["CURRENT_1_2_3"],
                                    "SIMPLE_EN"))
    elif stage == "b2-1a":
        max_bw = int(sys.argv[2])
        for pn, costs in BW_PATTERNS.items():
            for bn, board in BOARDS.items():
                rows.append(run_one("B-2", bn, board, max_bw, pn, costs, "UNLIMITED"))
    elif stage == "b2-1b":
        max_bw = int(sys.argv[2])
        for pn in sys.argv[3:]:
            for bn, board in BOARDS.items():
                rows.append(run_one("B-2", bn, board, max_bw, pn,
                                    BW_PATTERNS[pn], "SIMPLE_EN"))
    else:
        raise SystemExit("unknown stage: " + stage)
    emit(rows)


if __name__ == "__main__":
    main()
