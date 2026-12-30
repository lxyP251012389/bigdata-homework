# -*- coding: utf-8 -*-
"""选题爆款预测器 · 图形版（双击「启动_图形版.bat」打开）。

输入你想做的选题（标题），可选填账号粉丝数 → 点「测一测」→ 显示爆款概率。
预测逻辑与 topic_predictor.py 完全同一套（纯标准库，无需安装任何库）。
"""
import os
import sys
import tkinter as tk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from topic_predictor import predict, load_model  # noqa: E402

NAVY, ORANGE, BG, CARD, LINE = "#1F3A5F", "#D9733A", "#F4F7FA", "#FFFFFF", "#DFE7F0"
MUTED, INK = "#5A6678", "#1E293B"
F = "Microsoft YaHei UI"


class App:
    def __init__(self, root):
        self.root = root
        self.m = load_model()
        root.title("选题爆款预测器 · 抖音英语教学")
        root.geometry("860x620")
        root.minsize(780, 560)
        root.configure(bg=BG)

        # 顶栏
        top = tk.Frame(root, bg=NAVY, height=76)
        top.pack(fill="x")
        top.pack_propagate(False)
        tk.Label(top, text="选题爆款预测器", bg=NAVY, fg="white",
                 font=(F, 16, "bold")).place(x=24, y=14)
        tk.Label(top, text="输入一个你想做的选题 → 看它能不能成为爆款（抖音 · 英语教学）",
                 bg=NAVY, fg="#C9D8EA", font=(F, 9)).place(x=24, y=46)
        tk.Label(top, text="训练数据 %d 条 · 33 个账号" % self.m["n_train"],
                 bg=NAVY, fg="#C9D8EA", font=(F, 9)).place(relx=1.0, x=-20, y=30, anchor="e")

        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True, padx=22, pady=18)

        # 输入卡
        card = tk.Frame(body, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        card.pack(fill="x")
        tk.Label(card, text="① 你想做的选题（写成你打算发的标题）", bg=CARD, fg=NAVY,
                 font=(F, 10, "bold")).pack(anchor="w", padx=16, pady=(12, 0))
        self.ent = tk.Entry(card, font=(F, 12), relief="solid", bd=1,
                            highlightthickness=1, highlightbackground=LINE, highlightcolor=NAVY)
        self.ent.pack(fill="x", padx=16, pady=(6, 8), ipady=6)
        self.ent.insert(0, "零基础学英语，30天搞定音标")
        self.ent.bind("<Return>", lambda e: self.run())

        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", padx=16, pady=(0, 10))
        tk.Label(row, text="② 账号粉丝数（选填）", bg=CARD, fg=NAVY,
                 font=(F, 10, "bold")).pack(side="left")
        self.fans = tk.Entry(row, font=(F, 11), width=14, relief="solid", bd=1,
                             highlightthickness=1, highlightbackground=LINE, highlightcolor=NAVY)
        self.fans.pack(side="left", padx=(10, 8), ipady=3)
        self.fans.bind("<Return>", lambda e: self.run())
        tk.Label(row, text="不填 = 按中位账号 188.8 万粉算", bg=CARD, fg=MUTED,
                 font=(F, 8)).pack(side="left")
        tk.Button(row, text="测 一 测 →", bg=ORANGE, fg="white", activebackground="#C2612C",
                  activeforeground="white", relief="flat", font=(F, 11, "bold"),
                  padx=18, pady=5, cursor="hand2", command=self.run).pack(side="right")

        # 结果卡
        res = tk.Frame(body, bg=CARD, highlightbackground=LINE, highlightthickness=1)
        res.pack(fill="both", expand=True, pady=(16, 0))
        self.t_lbl = tk.Label(res, text="爆款概率", bg=CARD, fg=MUTED, font=(F, 9))
        self.t_lbl.pack(anchor="w", padx=16, pady=(14, 0))
        self.t_num = tk.Label(res, text="—", bg=CARD, fg=NAVY, font=(F, 40, "bold"))
        self.t_num.pack(anchor="w", padx=16)
        self.t_lv = tk.Label(res, text="左侧填好选题，点「测一测」", bg=CARD, fg=MUTED, font=(F, 11))
        self.t_lv.pack(anchor="w", padx=16, pady=(2, 6))
        self.t_bar = tk.Canvas(res, height=14, bg=CARD, highlightthickness=0)
        self.t_bar.pack(fill="x", padx=16, pady=(0, 2))
        self.t_bar.bind("<Configure>", lambda e: self._draw_bar())
        self.t_why = tk.Label(res, text="", bg=CARD, fg="#334155", font=(F, 9), justify="left")
        self.t_why.pack(anchor="w", padx=16, pady=(4, 0))
        self.t_adv = tk.Label(res, text="", bg="#F7F9FC", fg="#334155", font=(F, 10),
                              justify="left", wraplength=760, padx=10, pady=8)
        self.t_adv.pack(fill="x", padx=16, pady=(8, 6))
        tk.Label(res, text="口径：爆款 = 点赞 ≥ 5,479（训练数据前 25%）；5 折交叉验证：仅标题 AUC 0.46 ｜ 标题+粉丝 AUC 0.69。"
                           "光看标题几乎猜不出爆款，粉丝量才是主因。",
                 bg=CARD, fg="#8794A6", font=(F, 8), wraplength=760, justify="left").pack(anchor="w", padx=16, pady=(0, 10))

        self._prob = None

    def _draw_bar(self):
        c = self.t_bar
        c.delete("all")
        w = c.winfo_width()
        c.create_rectangle(0, 2, w, 12, fill="#E8EEF6", outline="")
        if self._prob is not None:
            fill = min(self._prob / 0.5, 1.0) * w
            c.create_rectangle(0, 2, fill, 12, fill=self._color, outline="")
        c.create_line(w / 2, 0, w / 2, 14, fill="#8794A6", width=2)
        c.create_text(w / 2, 24, text="25% = 一般水平", fill="#8794A6", font=(F, 7), anchor="n")
        c.create_text(w - 2, 24, text="50%", fill="#8794A6", font=(F, 7), anchor="ne")
        c.create_text(2, 24, text="0%", fill="#8794A6", font=(F, 7), anchor="nw")

    def run(self):
        title = self.ent.get().strip()
        if not title:
            self.ent.focus()
            return
        fs = self.fans.get().strip().replace(",", "").replace("，", "")
        fans = None
        if fs:
            try:
                fans = float(fs.replace("万", "0000"))
            except ValueError:
                fans = None
        try:
            prob, info = predict(title, fans, self.m)
        except Exception as e:  # noqa: BLE001
            self.t_lv.config(text="出错了：%s" % e)
            return
        self._prob = prob
        self._color = "#D9733A" if prob >= 0.45 else ("#1F3A5F" if prob >= 0.28 else "#64748B")
        self.t_num.config(text="%.1f%%" % (prob * 100), fg=self._color)
        self.t_lv.config(text="【%s】 %s" % (info["level"], info["advice"]), fg="#334155")
        self.t_why.config(
            text="分数拆解：基础 %.2f ｜ 账号体量（%s）%+.2f ｜ 标题用词 %+.2f"
                 % (info["base"], info["fans_used"], info["fans_part"], info["text_part"]))
        self.t_adv.config(
            text="= 「点赞 ≥ %.0f」的估计概率（训练数据里只有 25%% 的视频能做到）。%s"
                 % (self.m["q75"], "你没填粉丝数，按中位账号算；填上真实粉丝数会更准。"
                    if fans is None else ""))
        self._draw_bar()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
