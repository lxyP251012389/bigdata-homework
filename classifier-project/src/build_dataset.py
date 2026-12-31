# -*- coding: utf-8 -*-
"""
构建作业版防泄漏数据集（选题潜力初筛）—— 两位成员两批采集合并。

输入（本地原始数据，不公开）：
  - 李欣妍采集：tmp/big_dataset_1200.json（25 位英语博主主页公开视频 1200 条，2026-12-23/24 采集）
  - 宋甜甜采集：tmp/hw_work/raw_600.xlsx（8 位考研/四六级英语博主主页公开视频 600 条，2026-12-28 提供）
输出：
  - output/hw/data/dataset_anonymized.csv   脱敏公开分析表（账号代号 A01… / B01…）
  - output/hw/data/dataset_anonymized.xlsx  同上（含字段说明 sheet）
  - tmp/hw_work/dataset_full.json           本地工作版（含昵称、链接，不公开）
  - tmp/hw_work/account_map.csv             账号代号映射（不公开）

统一规则（两批同口径）：
  1. 稳定观察窗：采集截止 2026-12-24，仅保留发布满 14 天（发布日期 <= 2026-12-10）的内容
  2. 李欣妍批剔除置顶视频（is_top=1，发布后运营动作）；宋甜甜批原始表无置顶标记（已知局限，DATA_CARD 披露）
  3. 账号历史基线：同账号按发布时间升序，取当前条目之前最近 20 条（不足 5 条历史的条目剔除），
     基线 = 此前点赞中位数（只用早于当前条目的历史作品）
  4. 标签 y：相对倍率 = (点赞 + 1) / (历史中位数 + 1) >= 2.0 → 1（高于账号常态），否则 0
  5. 两批共有字段才进入特征 X：标题/文案、话题标签、选题类型、发布星期、标题长度、标签数、
     账号此前历史中位数；粉丝数、时长、发布小时仅李欣妍批有，保留在表中但不入模型
  6. 发布后结果（点赞/评论/收藏/转发）只用于构造标签与审计，不进入 X
"""
import csv
import json
import os
import re
import statistics
import datetime
from collections import Counter, defaultdict

from openpyxl import load_workbook

from topics import classify_topic

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
RAW_A = os.path.join(ROOT, "tmp", "big_dataset_1200.json")
RAW_B = os.path.join(ROOT, "tmp", "hw_work", "raw_600.xlsx")
OUT_DATA = os.path.join(ROOT, "output", "hw", "data")
OUT_WORK = os.path.join(ROOT, "tmp", "hw_work")

COLLECT_DATE = datetime.date(2026, 12, 24)   # 采集截止日
OBSERVE_DAYS = 14                             # 稳定观察窗：发布满 14 天
CUT_DATE = (COLLECT_DATE - datetime.timedelta(days=OBSERVE_DAYS)).isoformat()  # 2026-12-10
MIN_PRIOR = 5                                 # 至少 5 条此前历史
PRIOR_WINDOW = 20                             # 此前最近 20 条
POS_MULTIPLE = 2.0                            # 相对倍率阈值

TZ8 = datetime.timezone(datetime.timedelta(hours=8))


def norm_text(t):
    return re.sub(r"[\s#]+", "", (t or "").strip()).lower()


def load_batch_a():
    """李欣妍批：1200 条 json。"""
    raw = json.load(open(RAW_A, encoding="utf-8"))
    assert len({x["aweme_id"] for x in raw}) == len(raw), "aweme_id 应唯一"
    items = []
    for x in raw:
        if x.get("is_top"):
            continue  # 剔除置顶
        dt = datetime.datetime.fromtimestamp(x["create_time"], TZ8)
        items.append({
            "batch": "A", "collector": "李欣妍",
            "nick": x["nick"], "aweme_id": x["aweme_id"], "url": x.get("url", ""),
            "date": dt.strftime("%Y-%m-%d"), "hour": dt.hour,
            "title": (x.get("title") or "").strip(),
            "hashtags_list": x.get("hashtags") or [],
            "duration_s": int(x.get("duration_s") or 0),
            "fans": int(x.get("fans") or 0),
            "digg": int(x.get("digg") or 0), "comment": int(x.get("comment") or 0),
            "collect": int(x.get("collect") or 0), "share": int(x.get("share") or 0),
            "_order": x["create_time"],
        })
    return items, len(raw)


def load_batch_b():
    """宋甜甜批：600 条 xlsx（列：序号,账号名称,视频标题,发布时间,点赞,评论,转发,收藏,互动合计,视频链接）。"""
    wb = load_workbook(RAW_B, data_only=True)
    ws = wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    data = rows[1:]
    items = []
    for r in data:
        if r is None or not any(r):
            continue
        seq, nick, title, date, digg, comment, share, collect, _total, url = (list(r) + [None] * 10)[:10]
        title = (title or "").strip()
        date = str(date)[:10]
        tags = re.findall(r"#([^\s#]+)", title)
        items.append({
            "batch": "B", "collector": "宋甜甜",
            "nick": str(nick).strip(), "aweme_id": str(url).rstrip("/").split("/")[-1],
            "url": str(url).strip(),
            "date": date, "hour": None,
            "title": title, "hashtags_list": tags,
            "duration_s": None, "fans": None,
            "digg": int(digg or 0), "comment": int(comment or 0),
            "collect": int(collect or 0), "share": int(share or 0),
            "_order": int(seq) if seq is not None else 0,
        })
    return items, len(data)


def main():
    os.makedirs(OUT_DATA, exist_ok=True)
    os.makedirs(OUT_WORK, exist_ok=True)

    a_items, n_raw_a = load_batch_a()
    b_items, n_raw_b = load_batch_b()
    n_a0, n_b0 = len(a_items), len(b_items)

    # 观察窗
    a_win = [x for x in a_items if x["date"] <= CUT_DATE]
    b_win = [x for x in b_items if x["date"] <= CUT_DATE]
    n_a1, n_b1 = len(a_win), len(b_win)

    # 账号内按时间排序，计算此前历史中位数
    rows = []
    dropped_hist = {"A": 0, "B": 0}
    for batch, xs in (("A", a_win), ("B", b_win)):
        by = defaultdict(list)
        for x in xs:
            by[x["nick"]].append(x)
        for nick, arr in by.items():
            arr.sort(key=lambda z: (z["date"], z["_order"]))
            for i, x in enumerate(arr):
                prior = arr[max(0, i - PRIOR_WINDOW):i]
                if len(prior) < MIN_PRIOR:
                    dropped_hist[batch] += 1
                    continue
                med = statistics.median([p["digg"] for p in prior])
                rel = (x["digg"] + 1) / (med + 1)
                rows.append({**x, "prior_n": len(prior), "prior_median_digg": med,
                             "rel_multiple": round(rel, 4), "label": 1 if rel >= POS_MULTIPLE else 0})

    # 账号代号：A 批按粉丝降序 A01…；B 批按原表出现顺序 B01…
    a_fans = {}
    for x in a_items:
        a_fans[x["nick"]] = max(a_fans.get(x["nick"], 0), x["fans"])
    a_ordered = sorted(a_fans, key=lambda n: (-a_fans[n], n))
    code = {n: f"A{i + 1:02d}" for i, n in enumerate(a_ordered)}
    b_seen = []
    for x in b_items:
        if x["nick"] not in b_seen:
            b_seen.append(x["nick"])
    for i, n in enumerate(b_seen):
        code[n] = f"B{i + 1:02d}"
    # 防止同名账号跨批（理论不会，断言一下）
    assert len(set(code)) == len(a_ordered) + len(b_seen), "账号代号冲突"

    # 排序生成 sample_id
    rows.sort(key=lambda r: (r["batch"], code[r["nick"]], r["date"], r["_order"]))
    out = []
    for i, r in enumerate(rows, 1):
        d = datetime.date.fromisoformat(r["date"])
        tags = r["hashtags_list"]
        out.append({
            "sample_id": f"S{i:04d}",
            "collector": r["collector"],
            "account_code": code[r["nick"]],
            "publish_date": r["date"],
            "publish_weekday": d.weekday() + 1,
            "publish_hour": r["hour"] if r["hour"] is not None else "",
            "title": r["title"],
            "hashtags": " ".join("#" + h for h in tags),
            "topic_type": classify_topic(r["title"], tags)[0],
            "duration_s": r["duration_s"] if r["duration_s"] is not None else "",
            "title_len": len(r["title"]),
            "n_hashtags": len(tags),
            "fans": r["fans"] if r["fans"] is not None else "",
            "prior_n": r["prior_n"],
            "prior_median_digg": r["prior_median_digg"],
            "digg": r["digg"], "comment": r["comment"],
            "collect": r["collect"], "share": r["share"],
            "rel_multiple": r["rel_multiple"], "label": r["label"],
            # 仅本地工作版
            "_batch": r["batch"], "_nick": r["nick"], "_aweme_id": r["aweme_id"], "_url": r["url"],
        })

    # ---- 账号历史统计特征（只用当前条目之前的历史，最多 20 条有效样本）----
    # prior_hit_rate: 此前 20 条中相对倍率>=2 的比例
    # prior_mean_ratio: 此前 20 条相对倍率均值
    # prior_iqr_ratio: 此前 20 条点赞 (P75-P25)/(中位数+1)
    # prior_max_ratio: 此前 20 条最大点赞/(中位数+1)
    # days_since_prev: 距上一条发布天数
    # prior_span_days: 此前窗口的时间跨度（天）
    # acct_age_days: 账号最早条目到当前条目的天数
    hist_cols = ["prior_hit_rate", "prior_mean_ratio", "prior_iqr_ratio", "prior_max_ratio",
                 "days_since_prev", "prior_span_days", "acct_age_days"]
    for r in out:
        for c in hist_cols:
            r[c] = 0.0
    by_acct = defaultdict(list)
    for i, r in enumerate(out):
        by_acct[r["account_code"]].append(i)
    for acct, idxs in by_acct.items():
        idxs.sort(key=lambda i: (out[i]["publish_date"], out[i]["sample_id"]))
        dts = [datetime.date.fromisoformat(out[i]["publish_date"]).toordinal() for i in idxs]
        diggs = [float(out[i]["digg"]) for i in idxs]
        meds = [float(out[i]["prior_median_digg"]) for i in idxs]
        rel = [(d + 1) / (m + 1) for d, m in zip(diggs, meds)]
        for k, i in enumerate(idxs):
            if k == 0:
                out[i].update({"prior_hit_rate": 0.0, "prior_mean_ratio": 1.0, "prior_iqr_ratio": 0.0,
                               "prior_max_ratio": 1.0, "days_since_prev": 30, "prior_span_days": 0,
                               "acct_age_days": 0})
                continue
            lo = max(0, k - 20)
            hr = rel[lo:k]; hd = sorted(diggs[lo:k]); hdt = dts[lo:k]
            med_hd = statistics.median(hd)
            q1 = hd[int(0.25 * (len(hd) - 1))]; q3 = hd[int(0.75 * (len(hd) - 1))]
            out[i].update({
                "prior_hit_rate": round(sum(1 for x in hr if x >= 2) / len(hr), 4),
                "prior_mean_ratio": round(sum(hr) / len(hr), 4),
                "prior_iqr_ratio": round((q3 - q1) / (med_hd + 1), 4),
                "prior_max_ratio": round(max(hd) / (med_hd + 1), 4),
                "days_since_prev": int(dts[k] - dts[k - 1]),
                "prior_span_days": int(dts[k - 1] - hdt[0]),
                "acct_age_days": int(dts[k] - dts[0]),
            })

    pub_cols = ["sample_id", "collector", "account_code", "publish_date", "publish_weekday", "publish_hour",
                "title", "hashtags", "topic_type", "duration_s", "title_len", "n_hashtags",
                "fans", "prior_n", "prior_median_digg", "digg", "comment", "collect", "share",
                "rel_multiple", "label",
                "prior_hit_rate", "prior_mean_ratio", "prior_iqr_ratio", "prior_max_ratio",
                "days_since_prev", "prior_span_days", "acct_age_days"]
    with open(os.path.join(OUT_DATA, "dataset_anonymized.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=pub_cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(out)

    # 写 xlsx（数据 + 字段说明）
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = Workbook(); ws = wb.active; ws.title = "分析表_脱敏"
    ws.append(pub_cols)
    for c in ws[1]:
        c.font = Font(bold=True); c.fill = PatternFill("solid", fgColor="DDEBF7")
    for r in out:
        ws.append([r.get(c, "") for c in pub_cols])
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = ws.dimensions
    ws2 = wb.create_sheet("字段说明")
    field_doc = [
        ("字段", "角色", "说明", "获取时间点"),
        ("sample_id", "核验溯源", "稳定唯一编号 S0001…（按账号+发布时间排序）", "采集时生成"),
        ("collector", "核验溯源", "采集成员：李欣妍 / 宋甜甜", "采集时记录"),
        ("account_code", "核验溯源", "账号代号 A01…A25（李欣妍批，按粉丝降序）/ B01…B08（宋甜甜批）；真实昵称不公开", "采集时脱敏"),
        ("publish_date / publish_weekday / publish_hour", "X 特征", "发布日期、星期(1=周一…7=周日)、小时；小时仅李欣妍批有", "发布前可规划"),
        ("title", "X 特征", "视频标题/文案（含 # 话题）", "发布前"),
        ("hashtags", "X 特征", "话题标签（# 开头，空格分隔）", "发布前"),
        ("topic_type", "X 特征 / 审计维度", "选题类型（12 类，关键词规则自动归类，只用文本）", "发布前"),
        ("duration_s", "X 特征（仅A批）", "视频时长（秒）；宋甜甜批未采集，不入模型", "发布前"),
        ("title_len / n_hashtags", "X 特征", "标题字数、话题标签个数", "发布前"),
        ("fans", "X 特征（仅A批）", "账号粉丝数（采集时点）；宋甜甜批未采集，不入模型", "采集时点（账号级）"),
        ("prior_n", "X 特征", "该账号此前历史作品条数（最多 20 条，至少 5 条）", "发布前"),
        ("prior_median_digg", "X 特征", "该账号此前最近 20 条作品点赞中位数（只用早于当前条目的历史）", "发布前（历史已稳定）"),
        ("digg / comment / collect / share", "y 标签依据（禁入 X）", "发布后累计点赞/评论/收藏/转发，仅用于构造标签与审计", "发布后"),
        ("rel_multiple", "y 标签依据", "相对倍率 = (点赞+1)/(此前历史中位数+1)", "发布后计算"),
        ("label", "y 标签", "1 = 相对倍率 ≥ 2.0（高于账号常态，有潜力选题）；0 = 接近/低于账号常态", "发布后计算"),
        ("prior_hit_rate / prior_mean_ratio", "X 特征（上下文）", "该账号此前最近20条中，相对倍率≥2的比例 / 相对倍率均值（只用历史）", "发布前（历史已稳定）"),
        ("prior_iqr_ratio / prior_max_ratio", "X 特征（上下文）", "此前20条点赞的 (P75-P25)/(中位数+1)、最大/(中位数+1)，衡量历史波动", "发布前（历史已稳定）"),
        ("days_since_prev / prior_span_days / acct_age_days", "X 特征（上下文）", "距上一条天数 / 此前窗口时间跨度 / 账号最早条目至今的天数", "发布前（历史已稳定）"),
    ]
    for row in field_doc:
        ws2.append(list(row))
    for c in ws2[1]:
        c.font = Font(bold=True); c.fill = PatternFill("solid", fgColor="DDEBF7")
    for col, wd in zip("ABCD", (30, 22, 70, 22)):
        ws2.column_dimensions[col].width = wd
    for col, wd in zip(list("ABCDEFGHIJKLMNOPQRSTUVWXY"),
                       [9, 9, 10, 11, 8, 8, 42, 28, 12, 9, 8, 8, 10, 7, 12, 9, 8, 8, 8, 9, 6, 10, 10, 10, 10, 10, 10, 10]):
        ws.column_dimensions[col].width = wd
    wb.save(os.path.join(OUT_DATA, "dataset_anonymized.xlsx"))

    # 本地工作版与映射
    json.dump(out, open(os.path.join(OUT_WORK, "dataset_full.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    with open(os.path.join(OUT_WORK, "account_map.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["account_code", "nick", "batch", "collector", "n_raw"])
        for n in a_ordered:
            w.writerow([code[n], n, "A", "李欣妍", sum(1 for x in a_items if x["nick"] == n)])
        for n in b_seen:
            w.writerow([code[n], n, "B", "宋甜甜", sum(1 for x in b_items if x["nick"] == n)])

    # 统计
    n = len(out)
    pos = sum(r["label"] for r in out)
    accts = sorted({r["account_code"] for r in out})
    print(f"李欣妍批：原始 {n_raw_a} → 剔置顶后 {n_a0} → 满14天 {n_a1} → 剔历史不足 {dropped_hist['A']} → 有效 {sum(1 for r in out if r['collector'] == '李欣妍')}")
    print(f"宋甜甜批：原始 {n_raw_b} → 满14天 {n_b1} → 剔历史不足 {dropped_hist['B']} → 有效 {sum(1 for r in out if r['collector'] == '宋甜甜')}")
    print(f"合计有效 {n} 条 / {len(accts)} 位博主；正例(≥{POS_MULTIPLE}倍) {pos} 条 ({pos / n:.1%})，负例 {n - pos} 条 ({1 - pos / n:.1%})")
    cnt = Counter(r["account_code"] for r in out)
    posc = Counter(r["account_code"] for r in out if r["label"] == 1)
    for a in accts:
        print(f"  {a}: n={cnt[a]:>2} 正例={posc[a]:>2} ({posc[a] / cnt[a]:.0%})")
    print("选题分布：", dict(Counter(r["topic_type"] for r in out)))
    print("rel 分位：", {p: round(sorted(r["rel_multiple"] for r in out)[int(p * (n - 1))], 2)
                          for p in (0.25, 0.5, 0.75, 0.9, 0.95)})
    return out


if __name__ == "__main__":
    main()
