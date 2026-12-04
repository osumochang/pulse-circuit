# 実験7-B：Analyze型の実行効率（シーモ指定 2026-12-04）
# 解析100%到達後、Pulseで消費されるまでに何スキャンかかり、間に何が起動したかを記録する。
# 倍率・数値は変更しない。対象は解析を使う構成（候補A・候補B・精密型）。
import importlib.util, sys
from collections import Counter

spec = importlib.util.spec_from_file_location("exp", "exp_shield_sim.py")
sim = importlib.util.module_from_spec(spec); sys.modules["exp"] = sim; spec.loader.exec_module(sim)
sim.run_sanity_tests()
CT, CD, S = sim.ChipType, sim.ConditionType, sim.SlotConfig
presets = sim.create_presets()

SR = sim.BuildConfig(name="SHIELD_ROTATION", slots=(
    S(1, CT.SHIELD, CD.RECENT_HIT), S(2, CT.SHIELD, CD.ALWAYS),
    S(3, CT.RADAR, CD.NOT_CAPTURED), S(4, CT.PULSE, CD.ALWAYS)))
CAND_A = sim.BuildConfig(name="候補A", slots=(
    S(1, CT.PULSE, CD.ALWAYS), S(2, CT.RADAR, CD.NOT_CAPTURED),
    S(3, CT.ANALYZE, CD.CAPTURED_AND_ANALYZE_UNDER_100), S(4, CT.PULSE, CD.ALWAYS)))
CAND_B = sim.BuildConfig(name="候補B", slots=(
    S(1, CT.RADAR, CD.NOT_CAPTURED), S(2, CT.PULSE, CD.ALWAYS),
    S(3, CT.PULSE, CD.ALWAYS), S(4, CT.ANALYZE, CD.CAPTURED_AND_ANALYZE_UNDER_100)))
CAND_D = sim.BuildConfig(name="候補D", slots=(
    S(1, CT.PULSE, CD.ALWAYS), S(2, CT.RADAR, CD.NOT_CAPTURED),
    S(3, CT.PULSE, CD.ALWAYS), S(4, CT.PULSE, CD.EN_GTE_40)))

MATCHES = [
    (CAND_A, SR), (CAND_A, CAND_D), (CAND_A, presets["標準型"]),
    (CAND_B, SR), (CAND_B, CAND_D),
    (presets["精密型"], presets["標準型"]), (presets["精密型"], presets["防御型"]),
    (presets["精密型"], SR),
]

all_events = []
for atk, dfn in MATCHES:
    r = sim.simulate_battle(atk, dfn)
    me = r.state_a
    evs = list(me.analyze_events)
    if me.analyze_pending is not None:
        evs.append({**me.analyze_pending, "outcome": "戦闘終了まで未消費", "wait": None})
    print(f"{atk.name} vs {dfn.name}: 到達 {me.analyze_reached} 消費 {me.analyze_consumed} | "
          f"解析EN {me.en_by_chip.get('解析', 0):.0f} パルス {me.pulse_fires}回 与ダメ {me.damage_dealt:.0f} | {r.duration_sec:.0f}s")
    for ev in evs:
        acts = "→".join(ev["acts"]) if ev["acts"] else "（なし）"
        wait = f"{ev['wait']}スキャン" if ev["wait"] is not None else "―"
        print(f"    到達後の待ち: {wait} | 間の起動: {acts} | 結果: {ev['outcome']}")
        all_events.append(ev)

print()
print("=== 全イベント集計 ===")
outcomes = Counter(ev["outcome"] for ev in all_events)
print("結果内訳:", dict(outcomes), f"（全{len(all_events)}回到達）")
waits = [ev["wait"] for ev in all_events if ev["wait"] is not None]
if waits:
    print(f"消費までの待ちスキャン: 平均 {sum(waits)/len(waits):.1f} / 最大 {max(waits)} / 最小 {min(waits)}（1スキャン=0.5秒）")
interv = Counter()
for ev in all_events:
    interv.update(ev["acts"])
print("到達〜消費/終了の間に起動したチップ:", dict(interv))
