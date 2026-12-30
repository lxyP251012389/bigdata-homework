# -*- coding: utf-8 -*-
"""
20 条盲测统计：读 blind_test/ 下导出的 盲测记录_*.json 与 blind_test_key.csv，计算纯人工 vs 模型辅助的准确率、耗时与改判案例。

用法：python src/blind_test_stats.py [盲测记录.json]
（不传参数则自动找 blind_test/ 目录下最新的 盲测记录_*.json）
"""
import os
import sys
import json
import glob
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
HW = os.path.abspath(os.path.join(HERE, ".."))
BT = os.path.join(HW, "blind_test")
KEY = os.path.join(BT, "blind_test_key.csv")
META = os.path.join(HW, "results", "run_meta.json")


def main():
    if len(sys.argv) > 1:
        rec_path = sys.argv[1]
    else:
        cands = sorted(glob.glob(os.path.join(BT, "盲测记录_*.json")))
        if not cands:
            raise SystemExit("未找到 blind_test/盲测记录_*.json，请先在 blind_test.html 完成盲测并导出记录")
        rec_path = cands[-1]
    rec = json.load(open(rec_path, encoding="utf-8"))
    rec_name = os.path.basename(rec_path)
    src = rec.get("source") or ""
    if src == "ai_assistant":
        print("[注意] 这份记录是 AI 助手代点生成的，不是成员本人作答，不能当原始打分凭证；成员本人重做后覆盖即可。")
    elif not rec.get("records") or rec["records"][0].get("first") is None:
        raise SystemExit("记录格式不对：没有逐条作答")
    # 原始凭证（手写拍照 / 屏幕截图 / 导出 JSON）必须留在 blind_test/原始凭证/ 下
    evid_dir = os.path.join(BT, "原始凭证")
    evid = sorted(os.listdir(evid_dir)) if os.path.isdir(evid_dir) else []
    evid = [f for f in evid if not f.startswith(".") and not f.lower().endswith(".md")]
    print("原始凭证目录 blind_test/原始凭证/ 里有 %d 个文件" % len(evid))
    if not evid:
        print("[注意] 还没有现场拍照/截图凭证。请成员本人重做时用手机拍一张屏幕照片或截图放进该目录。")
    key = pd.read_csv(KEY, dtype={"tid": str})
    thr = json.load(open(META, encoding="utf-8"))["thr_m1"] if os.path.exists(META) else 0.45
    kmap = key.set_index("tid").to_dict("index")

    rows = []
    for r in rec["records"]:
        k = kmap[r["tid"]]
        y = int(k["label"])
        first = int(r["first"]); final = int(r["final"]); prob = float(k["prob"])
        model_pred = 1 if prob >= thr else 0
        rows.append({
            "tid": r["tid"], "sample_id": k["sample_id"], "label": y, "model_prob": round(prob, 3),
            "model_pred": model_pred,
            "first_judge": first, "first_correct": int(first == y),
            "first_ms": int(r["first_ms"]),
            "final_judge": final, "final_correct": int(final == y),
            "rejudged": bool(r["rejudged"]), "second_ms": int(r.get("second_ms", 0)),
            "rel_multiple": k.get("rel_multiple"), "digg": k.get("digg"),
        })
    df = pd.DataFrame(rows)

    # 汇总
    n = len(df)
    human_acc = df["first_correct"].mean()
    assist_acc = df["final_correct"].mean()
    model_acc = (df["model_pred"] == df["label"]).mean()
    rej = df[df["rejudged"]]
    # 盲信偏差：人工原判对，改判后错；人工纠偏：人工原判错，最终对（坚持原判改错? 不可能；或改判后对）
    blind_follow = rej[(rej["first_correct"] == 1) & (rej["final_correct"] == 0)]
    human_fix = df[(df["first_correct"] == 0) & (df["final_correct"] == 1)]
    summary = {
        "n": n,
        "tester": rec.get("tester", "成员"),
        "source": src or "member",
        "evidence_file": rec_name,
        "threshold": thr,
        "human_accuracy": round(float(human_acc), 3),
        "assisted_accuracy": round(float(assist_acc), 3),
        "model_accuracy": round(float(model_acc), 3),
        "human_avg_sec": round(float(df["first_ms"].mean() / 1000), 1),
        "assisted_avg_sec": round(float(df["second_ms"].mean() / 1000), 1),
        "human_total_sec": round(float(df["first_ms"].sum() / 1000), 1),
        "assisted_total_sec": round(float(df["second_ms"].sum() / 1000), 1),
        "rejudge_count": int(len(rej)),
        "blind_follow_count": int(len(blind_follow)),
        "human_fix_count": int(len(human_fix)),
        "blind_follow_tids": blind_follow["tid"].tolist(),
        "human_fix_tids": human_fix["tid"].tolist(),
    }
    df.to_csv(os.path.join(BT, "blind_test_records_merged.csv"), index=False, encoding="utf-8-sig")
    with pd.ExcelWriter(os.path.join(BT, "blind_test_results.xlsx"), engine="openpyxl") as xw:
        pd.DataFrame([{"指标": k, "值": v} for k, v in summary.items()]).to_excel(xw, sheet_name="汇总", index=False)
        df.to_excel(xw, sheet_name="逐条记录", index=False)
        # 典型案例
        cases = df[(df["rejudged"]) | (df["first_correct"] == 0) | (df["model_pred"] != df["label"])]
        cases.to_excel(xw, sheet_name="改判与分歧案例", index=False)
    json.dump(summary, open(os.path.join(BT, "blind_test_results.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("已覆盖写入 blind_test_results.json / blind_test_results.xlsx / blind_test_records_merged.csv（来源：%s）" % rec_name)
    print("盲测汇总：", json.dumps(summary, ensure_ascii=False, indent=1))
    print("改判明细：")
    for _, r in rej.iterrows():
        print(f"  {r['tid']}: 人工 {r['first_judge']} → 最终 {r['final_judge']}（真实 {r['label']}，模型 {r['model_pred']}，"
              f"人工{'对' if r['first_correct'] else '错'}→最终{'对' if r['final_correct'] else '错'}）")
    return summary


if __name__ == "__main__":
    main()
