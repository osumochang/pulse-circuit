# Phase 2 初期分析：プリセット16戦の詳細統計と、防御型の敗因切り分け実験
import importlib.util
from collections import defaultdict

import sys

spec = importlib.util.spec_from_file_location("sim", "phase1_sim_utf8.py")
sim = importlib.util.module_from_spec(spec)
sys.modules["sim"] = sim
spec.loader.exec_module(sim)

presets = sim.create_presets()
names = list(presets.keys())

# --- 1. 詳細統計（16戦、ミラーは片側のみ数える既存方式に合わせず、ここでは全出場を集計） ---
agg = {n: defaultdict(float) for n in names}
games = {n: 0 for n in names}
for a in names:
    for b in names:
        r = sim.simulate_battle(presets[a], presets[b])
        for s in (r.state_a, r.state_b):
            agg[s.build_name]["dmg"] += s.damage_dealt
            agg[s.build_name]["absorbed"] += s.shield_absorbed
            agg[s.build_name]["hp_taken"] += 100.0 - s.hp if s.hp > 0 else 100.0
            for slot in s.slots:
                agg[s.build_name][f"run_{slot.config.chip_type.name}"] += slot.run_count
            games[s.build_name] += 1

print("=== 詳細統計（16戦・全32出場の平均） ===")
for n in names:
    g = games[n]
    a = agg[n]
    print(
        f"{n}: 与ダメ{g and a['dmg']/g:.1f} 盾吸収{a['absorbed']/g:.1f} "
        f"起動[レーダー{a['run_RADAR']/g:.1f} 解析{a['run_ANALYZE']/g:.1f} "
        f"パルス{a['run_PULSE']/g:.1f} シールド{a['run_SHIELD']/g:.1f}] /試合"
    )

# --- 2. 実験：防御型の構成バリエーション（チップ仕様は変えず、プリセットの組み方だけ変える） ---
CT, CD = sim.ChipType, sim.ConditionType
S = sim.SlotConfig
variants = {
    "防御改A（パルス常時をS2へ）": sim.BuildConfig(name="防御改A", slots=(
        S(1, CT.SHIELD, CD.RECENT_HIT), S(2, CT.PULSE, CD.ALWAYS),
        S(3, CT.RADAR, CD.NOT_CAPTURED), S(4, CT.ANALYZE, CD.CAPTURED_AND_ANALYZE_UNDER_100))),
    "防御改B（パルス条件をEN>=40へ）": sim.BuildConfig(name="防御改B", slots=(
        S(1, CT.SHIELD, CD.RECENT_HIT), S(2, CT.RADAR, CD.NOT_CAPTURED),
        S(3, CT.PULSE, CD.EN_GTE_40), S(4, CT.ANALYZE, CD.CAPTURED_AND_ANALYZE_UNDER_100))),
    "防御改C（A+B両方）": sim.BuildConfig(name="防御改C", slots=(
        S(1, CT.SHIELD, CD.RECENT_HIT), S(2, CT.PULSE, CD.EN_GTE_40),
        S(3, CT.RADAR, CD.NOT_CAPTURED), S(4, CT.ANALYZE, CD.CAPTURED_AND_ANALYZE_UNDER_100))),
}

def record(build, presets_map):
    """build が他3プリセットと左右両配置で戦ったときの勝敗（6試合）"""
    w = l = d = 0
    for opp_name, opp in presets_map.items():
        for first, second in ((build, opp), (opp, build)):
            r = sim.simulate_battle(first, second)
            mine = "A" if first is build else "B"
            if r.winner == "DRAW":
                d += 1
            elif r.winner == mine:
                w += 1
            else:
                l += 1
    return w, l, d

base_w, base_l, base_d = record(presets["防御型"], presets)
print(f"\n=== 防御型（現行） vs 他3種・左右両配置6試合: {base_w}勝{base_l}敗{base_d}分 ===")
for vn, vb in variants.items():
    w, l, d = record(vb, presets)
    print(f"{vn}: {w}勝{l}敗{d}分")

# --- 3. 実験：速攻型の突出は「未捕捉0.6倍でも撃ち続ける効率」か。精密型の解析倍率を仮に上げたらどうなるか ---
# チップ仕様はコード定数のため、ここでは精密型の勝敗だけ再確認し、倍率変更はシーモ検討事項として数値材料のみ出す
r = sim.simulate_battle(presets["精密型"], presets["速攻型"])
print(f"\n精密 vs 速攻（精密A）: winner={r.winner} 精密与ダメ={r.state_a.damage_dealt} 速攻与ダメ={r.state_b.damage_dealt} 決着={r.duration_sec}s")
r2 = sim.simulate_battle(presets["防御型"], presets["速攻型"])
print(f"防御 vs 速攻（防御A）: winner={r2.winner} 防御与ダメ={r2.state_a.damage_dealt} 盾吸収={r2.state_a.shield_absorbed} 速攻与ダメ={r2.state_b.damage_dealt} 決着={r2.duration_sec}s")
