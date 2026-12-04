# 実験4（改）：SHIELD_ROTATION への対抗構成探索（シーモ指定 2026-12-03）
# 条件：チップ数値の変更なし／シールド性能変更なし／タイムアップ判定変更なし。構成のみで対抗できるかを見る。
import importlib.util, sys

spec = importlib.util.spec_from_file_location("exp", "exp_shield_sim.py")
sim = importlib.util.module_from_spec(spec); sys.modules["exp"] = sim; spec.loader.exec_module(sim)
sim.run_sanity_tests()
CT, CD, S = sim.ChipType, sim.ConditionType, sim.SlotConfig
presets = sim.create_presets()

# 基準ビルド（実験用ベンチマーク。正式プリセットへの採用は未決定）
SHIELD_ROTATION = sim.BuildConfig(name="SHIELD_ROTATION", slots=(
    S(1, CT.SHIELD, CD.RECENT_HIT), S(2, CT.SHIELD, CD.ALWAYS),
    S(3, CT.RADAR, CD.NOT_CAPTURED), S(4, CT.PULSE, CD.ALWAYS)))

CAND_A = sim.BuildConfig(name="候補A", slots=(
    S(1, CT.PULSE, CD.ALWAYS), S(2, CT.RADAR, CD.NOT_CAPTURED),
    S(3, CT.ANALYZE, CD.CAPTURED_AND_ANALYZE_UNDER_100), S(4, CT.PULSE, CD.ALWAYS)))
CAND_B = sim.BuildConfig(name="候補B", slots=(
    S(1, CT.RADAR, CD.NOT_CAPTURED), S(2, CT.PULSE, CD.ALWAYS),
    S(3, CT.PULSE, CD.ALWAYS), S(4, CT.ANALYZE, CD.CAPTURED_AND_ANALYZE_UNDER_100)))

def fmt_en(d):
    return " ".join(f"{k}:{v:.0f}" for k, v in sorted(d.items())) if d else "-"

def match(cand, label):
    for first, second in ((cand, SHIELD_ROTATION), (SHIELD_ROTATION, cand)):
        r = sim.simulate_battle(first, second)
        mine = "A" if first is cand else "B"
        me = r.state_a if mine == "A" else r.state_b
        op = r.state_b if mine == "A" else r.state_a
        res = "引分" if r.winner == "DRAW" else ("勝" if r.winner == mine else "敗")
        print(f"{label}（{mine}側） vs SHIELD_ROTATION: {res} | {r.duration_sec:.0f}s | "
              f"自HP {me.hp:.0f} 敵HP {op.hp:.0f} | 与ダメ {me.damage_dealt:.0f} 被吸収 {op.shield_absorbed:.0f} | "
              f"パルス {me.pulse_fires}回 解析100到達 {me.analyze_reached} 消費 {me.analyze_consumed} | "
              f"EN消費内訳 [{fmt_en(me.en_by_chip)}] EN残 {me.en:.0f}")
        print(f"    相手(SR): パルス {op.pulse_fires}回 盾展開 {op.shield_deploys}回 吸収 {op.shield_absorbed:.0f} EN消費内訳 [{fmt_en(op.en_by_chip)}] EN残 {op.en:.0f}")

print("=" * 100)
match(CAND_A, "候補A（二連パルス解析型）")
print("-" * 100)
match(CAND_B, "候補B（連続攻撃型）")
print("-" * 100)
match(presets["速攻型"], "現行速攻型")
