# EN統計・捕捉/解析計測（シーモ提案の追加計測を実験ブランチ phase1_sim_stats.py で実施）
import importlib.util
import sys
from collections import defaultdict

spec = importlib.util.spec_from_file_location("sim_stats", "phase1_sim_stats.py")
sim = importlib.util.module_from_spec(spec)
sys.modules["sim_stats"] = sim
spec.loader.exec_module(sim)

# 既存検証が壊れていないこと（統計追加はロジック不変更のはず）
sim.run_sanity_tests()

presets = sim.create_presets()
names = list(presets.keys())
agg = {n: defaultdict(float) for n in names}
games = {n: 0 for n in names}
max_balance_err = 0.0

for a in names:
    for b in names:
        r = sim.simulate_battle(presets[a], presets[b])
        for s in (r.state_a, r.state_b):
            err = abs(100.0 + s.en_regen_actual - s.en_consumed_total - s.en)
            max_balance_err = max(max_balance_err, err)
            agg[s.build_name]["consumed"] += s.en_consumed_total
            agg[s.build_name]["regen"] += s.en_regen_actual
            agg[s.build_name]["lost"] += s.en_regen_lost
            agg[s.build_name]["dmg"] += s.damage_dealt
            agg[s.build_name]["expire"] += s.capture_expire_count
            agg[s.build_name]["reach100"] += s.analyze_100_reach_count
            agg[s.build_name]["wasted100"] += s.analyze_100_wasted_count
            agg[s.build_name]["reset"] += s.analyze_reset_count
            games[s.build_name] += 1

print(f"EN収支の整合性（開始100+実回復-総消費=終了EN）の最大誤差: {max_balance_err:.4f}")
print("=== EN統計・捕捉/解析計測（16戦・全32出場の平均／試合） ===")
for n in names:
    g = games[n]
    a = agg[n]
    dpe = (a["dmg"] / a["consumed"]) if a["consumed"] else 0.0
    print(
        f"{n}: EN消費{a['consumed']/g:.0f} 実回復{a['regen']/g:.0f} 回復ロス{a['lost']/g:.0f} "
        f"与ダメ/EN {dpe:.2f} | 捕捉切れ{a['expire']/g:.1f}回 解析100到達{a['reach100']/g:.1f}回 "
        f"うち無駄{a['wasted100']/g:.1f}回 解析リセット{a['reset']/g:.1f}回"
    )
