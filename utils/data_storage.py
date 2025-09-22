from __future__ import annotations

import json
import re
import threading
import webbrowser
from pathlib import Path

import dash
import pandas as pd
import plotly.graph_objects as go
from dash import dcc, html, callback, Input, Output, State, MATCH
from openpyxl import Workbook
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter


def gnss2json(gnss_info_dict, local_log_dir):
    with open((Path(local_log_dir) / "total.json").as_posix(), 'w', encoding='utf-8') as f:
        json.dump(gnss_info_dict, f, ensure_ascii=False, indent=2)
    for case_name, gnss_infos in gnss_info_dict.items():
        with open((Path(local_log_dir) / f"{case_name}.jsonl").as_posix(), 'w', encoding='utf-8') as f:
            for gnss_info in gnss_infos:
                f.write(json.dumps(gnss_info, ensure_ascii=False) + '\n')


def gnss2xlsx(gnss_info_dict, local_log_dir):
    headers = []
    for k in gnss_info_dict[next(iter(gnss_info_dict))][0].keys():
        if re.search("_gsv_info", k):
            for i in range(4):
                headers.append(f"{k}{i + 1}")
        else:
            headers.append(k)
    CENTER = Alignment(horizontal="center", vertical="center")
    wb = Workbook()
    wb.remove(wb.active)
    for sheet_name, records in gnss_info_dict.items():
        ws = wb.create_sheet(sheet_name)
        for col, header in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=header)
            cell.alignment = CENTER
        for r_idx, rec in enumerate(records, start=2):
            gnss_values = []
            for k, v in rec.items():
                if re.search("_gsv_info", k):
                    for i in range(4):
                        gnss_values.append(f"{v[i][0]}, {v[i][1]}")
                else:
                    gnss_values.append(v)
            for c_idx, val in enumerate(gnss_values, 1):
                cell = ws.cell(row=r_idx, column=c_idx, value=val)
                cell.alignment = CENTER
        for col in ws.columns:
            max_len = max(len(str(c.value)) if c.value else 0 for c in col)
            ws.column_dimensions[get_column_letter(col[0].column)].width = max_len + 2
    wb.save((Path(local_log_dir) / "total.xlsx").as_posix())


"""
交互式 top4_cn 可视化（函数封装版）
依赖： pip install dash plotly pandas
"""


def gnss2dashboard(
        data: dict,
        *,
        port: int = 8050,
        open_browser: bool = True,
        debug: bool = False,
) -> None:
    """启动交互式 top4_cn Dashboard

    参数
    ----
    data          : 与示例相同结构的字典
    port          : 监听端口（默认 8050）
    open_browser  : 是否自动打开浏览器（默认 True）
    debug         : Dash debug / 热更新开关
    """

    # --------------------------------------------------
    # 1. DataFrame 与图形构造辅助
    # --------------------------------------------------
    def build_df(raw_list):
        df = pd.DataFrame(raw_list)

        # 处理 *_gsv_info -> *_gsv_info_str
        gsv_cols = [c for c in df.columns if c.endswith("_gsv_info")]
        for col in gsv_cols:
            df[f"{col}_str"] = df[col].apply(
                lambda lst: "<br>".join(f"({sv},{cn})" for sv, cn in lst)
            )

        # hover text
        def make_hover(row):
            lines = [f"UTC Time: {row['utc_time']}", f"top4_cn: {row['top4_cn']}"]
            for k, v in row.items():
                if k in ("utc_time", "top4_cn"):
                    continue
                if k.endswith("_gsv_info"):
                    lines.append(f"{k}:")
                    lines.extend(f"({sv},{cn})" for sv, cn in v)
                elif k.endswith("_str"):
                    continue
                else:
                    lines.append(f"{k}: {v}")
            return "<br>".join(lines)

        df["hovertext"] = df.apply(make_hover, axis=1)
        return df

    def build_figure(df):
        fig = go.Figure(
            go.Scatter(
                x=df["utc_time"],
                y=df["top4_cn"],
                mode="lines+markers",
                marker=dict(size=8, color="royalblue"),
                text=df["hovertext"],
                customdata=df.to_dict("records"),
                hovertemplate="%{text}<extra></extra>",
            )
        )
        fig.update_layout(
            xaxis_title="UTC Time",
            yaxis_title="top4_cn",
            hoverlabel=dict(bgcolor="white"),
            margin=dict(l=40, r=20, t=40, b=40),
        )
        return fig

    def format_detail(rec: dict) -> str:
        exclude_cols = {"hovertext"}
        lines = [f"UTC Time      : {rec.get('utc_time', '')}",
                 f"top4_cn       : {rec.get('top4_cn', '')}"]
        for k, v in rec.items():
            if k in ("utc_time", "top4_cn") or k.endswith("_str") or k in exclude_cols:
                continue
            if k.endswith("_gsv_info"):
                lines.append(f"{k:<14}:")
                lines.extend(f"  ({sv},{cn})" for sv, cn in v)
            else:
                lines.append(f"{k:<14}: {v}")
        return "\n".join(lines)

    # --------------------------------------------------
    # 2. 预处理所有子表 & 图形
    # --------------------------------------------------
    dfs = {k: build_df(v) for k, v in data.items()}
    figs = {k: build_figure(d) for k, d in dfs.items()}

    # --------------------------------------------------
    # 3. Dash 页面布局
    # --------------------------------------------------
    app = dash.Dash(__name__)
    tab_components = []
    for tab_key in data.keys():
        tab_components.append(
            dcc.Tab(
                label=tab_key,
                value=tab_key,
                children=[
                    dcc.Graph(id={"type": "graph", "index": tab_key},
                              figure=figs[tab_key],
                              config={"displaylogo": False}),
                    html.Pre(id={"type": "detail", "index": tab_key},
                             style={
                                 "background": "#f7f7f7",
                                 "padding": "0.6rem",
                                 "whiteSpace": "pre-wrap",
                                 "border": "1px solid #ddd",
                             })
                ]
            )
        )

    app.layout = html.Div(
        [
            html.H2("top4_cn Trend (click a point to inspect)"),
            dcc.Tabs(id="tabs", value=list(data.keys())[0], children=tab_components),
        ],
        style={"maxWidth": "1000px", "margin": "0 auto"},
    )

    # --------------------------------------------------
    # 4. 回调
    # --------------------------------------------------
    @callback(
        Output({"type": "graph", "index": MATCH}, "figure"),
        Output({"type": "detail", "index": MATCH}, "children"),
        Input({"type": "graph", "index": MATCH}, "clickData"),
        State({"type": "graph", "index": MATCH}, "figure"),
        State({"type": "graph", "index": MATCH}, "id"),
        prevent_initial_call=True,
    )
    def click_point(clickdata, fig, graph_id):
        if not clickdata:
            return fig, dash.no_update
        idx = clickdata["points"][0]["pointIndex"]
        key = graph_id["index"]
        df = dfs[key]

        # 标红被选点
        colors = ["royalblue"] * len(df)
        colors[idx] = "red"
        fig["data"][0]["marker"]["color"] = colors

        # 详情
        detail_text = format_detail(df.iloc[idx].to_dict())
        return fig, detail_text

    # --------------------------------------------------
    # 5. 启动服务器 & 自动弹出浏览器
    # --------------------------------------------------
    if open_browser:
        threading.Timer(1, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    app.run(debug=debug, port=port, use_reloader=False)
