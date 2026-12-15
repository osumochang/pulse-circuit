# -*- coding: utf-8 -*-
"""
PULSE//CIRCUIT 優先2 Step A：ENコスト・バランス検証

仕様：docs/specification/SPEC_PRIORITY2_STEPA_20261216.md
固定条件：C×P3、評価間隔0.2秒、MAX_BW=3、帯域コスト1/2/3、EN初期・最大100、30.0秒

第1段：コスト比4パターン × ボード4種（回復8/s固定）= 16ラン
第2段：有望なコスト比 × 回復量6/8/10/s × ボード4種

実行：python run_priority2_stepA.py
出力：標準出力に表、stepA_summary.csv をカレントに書き出す
"""

import csv
import statistics
import sys

from priority1_16slot_proto import Config, run

BOARDS = {
    "B2": ("HEAVY",) * 4 + ("NORMAL",) * 6 + ("LIGHT",) * 6,
    "B3": ("HEAVY", "NORMAL", "LIGHT", None) * 4,
    "HEAVY_HEAVY": ("HEAVY", "HEAVY", "HEAVY", "NORMAL") * 4,
    "LIGHT_HEAVY": ("LIGHT", "LIGHT", "LIGHT", "NORMAL") * 4,
}

# コストは EN 単位（内部では0.1単位に変換）
COST_PATTERNS = {
    "CURRENT_5_10_20": {"LIGHT": 5, "NORMAL": 10, "HEAVY": 20},
    "FLAT_8_10_12": {"LIGHT": 8, "NORMAL": 10, "HEAVY": 12},
    "CYCLE_5_10_18": {"LIGHT": 5, "NORMAL": 10, "HEAVY": 18},
    "MID_5_10_15": {"LIGHT": 5, "NORMAL": 10, "HEAVY": 15},
}

KINDS = ("LIGHT", "NORMAL", "HEAVY")


def run_one(board_name, board, pattern_name, costs, regen_per_s):
    cfg = Config(
        en_mode="SIMPLE_EN",
        activation="C",
        pointer="P3",
        scan_interval_ticks=2,          # 0.2s
        max_bw=3,
        board=board,
        en_costs={k: v * 10 for k, v in costs.items()},
        en_regen_per_tick=int(round(regen_per_s)),  # 0.1単位/ティック = 回復量/s と同数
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
    en_used = {k: act[k] * costs[k] for k in KINDS}
    total_act = sum(act.values())
    total_en = sum(en_used.values())
    lat_med = ("%.2f" % (statistics.median(res.latencies) / 10.0)
               if res.latencies else "")

    row = {
        "board": board_name,
        "pattern": pattern_name,
        "regen_per_s": regen_per_s,
        "total_activations": total_act,
        "act_LIGHT": act["LIGHT"], "act_NORMAL": act["NORMAL"], "act_HEAVY": act["HEAVY"],
        "share_LIGHT": "%.3f" % (act["LIGHT"] / total_act) if total_act else "",
        "share_NORMAL": "%.3f" % (act["NORMAL"] / total_act) if total_act else "",
        "share_HEAVY": "%.3f" % (act["HEAVY"] / total_act) if total_act else "",
        "en_used_LIGHT": en_used["LIGHT"], "en_used_NORMAL": en_used["NORMAL"],
        "en_used_HEAVY": en_used["HEAVY"], "en_used_total": total_en,
        "en_share_LIGHT": "%.3f" % (en_used["LIGHT"] / total_en) if total_en else "",
        "en_share_NORMAL": "%.3f" % (en_used["NORMAL"] / total_en) if total_en else "",
        "en_share_HEAVY": "%.3f" % (en_used["HEAVY"] / total_en) if total_en else "",
        "zero_LIGHT": "%d/%d" % (zero["LIGHT"], chips["LIGHT"]),
        "zero_NORMAL": "%d/%d" % (zero["NORMAL"], chips["NORMAL"]),
        "zero_HEAVY": "%d/%d" % (zero["HEAVY"], chips["HEAVY"]),
        "skip_en": res.skip_en,
        "skip_bw": res.skip_bw,
        "skip_total": res.skip_en + res.skip_bw,
        "latency_median_s": lat_med,
        "latency_cancelled": res.latency_cancelled_count,
        "en_overflow": "%.1f" % (res.en_overflow / 10.0),
    }
    return row


def main():
    rows = []

    # 第1段：コスト比比較（回復8/s固定）
    for pattern_name, costs in COST_PATTERNS.items():
        for board_name, board in BOARDS.items():
            rows.append(run_one(board_name, board, pattern_name, costs, 8))

    # 第2段：有望パターンの回復量比較（引数で指定、既定は周期比例と中間）
    phase2_patterns = sys.argv[1:] or ["CYCLE_5_10_18", "MID_5_10_15"]
    for pattern_name in phase2_patterns:
        costs = COST_PATTERNS[pattern_name]
        for regen in (6, 10):   # 8/s は第1段の結果を再利用
            for board_name, board in BOARDS.items():
                rows.append(run_one(board_name, board, pattern_name, costs, regen))

    print("| ボード | パターン | 回復/s | 総起動 | 起動 L/N/H | シェア L/N/H | EN消費 L/N/H | ゼロ起動 L/N/H | SKIP_EN | SKIP_BW | latency中央値 | 取消 |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        print("| %s | %s | %d | %d | %d/%d/%d | %s/%s/%s | %d/%d/%d | %s/%s/%s | %d | %d | %s | %d |" % (
            r["board"], r["pattern"], r["regen_per_s"], r["total_activations"],
            r["act_LIGHT"], r["act_NORMAL"], r["act_HEAVY"],
            r["share_LIGHT"], r["share_NORMAL"], r["share_HEAVY"],
            r["en_used_LIGHT"], r["en_used_NORMAL"], r["en_used_HEAVY"],
            r["zero_LIGHT"], r["zero_NORMAL"], r["zero_HEAVY"],
            r["skip_en"], r["skip_bw"], r["latency_median_s"], r["latency_cancelled"]))

    with open("stepA_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print("\nstepA_summary.csv written (%d rows)" % len(rows))


if __name__ == "__main__":
    main()
