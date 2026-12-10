# -*- coding: utf-8 -*-
"""
優先1 Step 3：CPU評価クロックとの噛み合わせ比較（1-A、6パターンすべて）

- ボード：NORMAL×16 / LIGHT×16
- スキャン間隔：0.2s / 0.5s / 1.0s
- 計 2 × 3 × 6 = 36 ラン

出力：step3_summary.csv
"""

import csv
import io
import statistics

from priority1_16slot_proto import Config, run, summary_row

PATTERNS = [("A", "P1"), ("A", "P3"), ("B", "P1"), ("B", "P3"), ("C", "P1"), ("C", "P3")]
BOARDS = [("NORMAL", ("NORMAL",) * 16), ("LIGHT", ("LIGHT",) * 16)]
INTERVALS = [2, 5, 10]   # 0.2s / 0.5s / 1.0s

rows = []
for board_name, board in BOARDS:
    for interval in INTERVALS:
        for act, ptr in PATTERNS:
            cfg = Config(en_mode="UNLIMITED", activation=act, pointer=ptr,
                         scan_interval_ticks=interval, board=board)
            res = run(cfg)
            row = summary_row(res)
            row["board"] = board_name
            acts = res.activations_per_slot
            row["act_min"] = min(acts)
            row["act_max"] = max(acts)
            row["act_zero_slots"] = sum(1 for x in acts if x == 0)
            row["latency_median_s"] = ("%.2f" % (statistics.median(res.latencies) / 10.0)
                                       if res.latencies else "")
            rows.append(row)
            print("done", board_name, cfg.label())

with io.open("step3_summary.csv", "w", encoding="utf-8", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
    w.writeheader()
    for r in rows:
        w.writerow(r)
print("wrote step3_summary.csv (%d rows)" % len(rows))
