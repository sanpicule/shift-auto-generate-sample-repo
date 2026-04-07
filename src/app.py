from __future__ import annotations

import calendar
import csv
import io
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent))

from scheduler import (
    SHIFT_AFTER_NIGHT,
    SHIFT_DAY,
    SHIFT_NIGHT,
    SHIFT_OFF,
    SHIFT_SUB_OFF,
    SHIFTS,
    SHIFT_LABELS,
    WEEKDAY_LABELS,
    DEFAULT_CONFIG,
    SchedulingConfig,
    ShiftType,
    StaffProfile,
    ShiftRequest,
    build_schedule,
    validate_schedule,
    resolve_requests,
)

SHIFT_JP: dict[str, str] = {
    SHIFT_OFF:         "休み",
    SHIFT_DAY:         "日勤",
    SHIFT_NIGHT:       "当直",
    SHIFT_AFTER_NIGHT: "明け",
    SHIFT_SUB_OFF:     "代休",
}
JP_TO_CODE: dict[str, str] = {v: k for k, v in SHIFT_JP.items()}
SHIFT_JP_OPTIONS: list[str] = [SHIFT_JP[s] for s in SHIFTS]

SHIFT_COLORS = {
    "日": "#C8E6FA",
    "直": "#FFE0B2",
    "明": "#C8F7DC",
    "代": "#E8D5F5",
    "休": "#F0F0F0",
}
SHIFT_BADGE_COLORS = {
    SHIFT_DAY:         ("#1976D2", "#E3F2FD"),
    SHIFT_NIGHT:       ("#E65100", "#FFF3E0"),
    SHIFT_AFTER_NIGHT: ("#2E7D32", "#E8F5E9"),
    SHIFT_SUB_OFF:     ("#6A1B9A", "#F3E5F5"),
    SHIFT_OFF:         ("#616161", "#F5F5F5"),
}

st.set_page_config(page_title="シフトかんたん生成", page_icon="🌸", layout="wide")

st.markdown("""
<style>
/* ─── 全体 ─── */
.block-container {
    padding-top: 4rem;
    padding-bottom: 3rem;
    max-width: 1200px;
}

/* ─── ヘッダーバナー ─── */
.hero {
    background: linear-gradient(135deg, #FF6B9D 0%, #C45EBD 50%, #7B68EE 100%);
    border-radius: 20px;
    padding: 2rem 2.5rem;
    color: white;
    margin-bottom: 1.5rem;
    box-shadow: 0 8px 32px rgba(255, 107, 157, 0.3);
}
.hero h1 {
    margin: 0 0 0.3rem 0;
    font-size: 2rem;
    font-weight: 800;
    letter-spacing: -0.5px;
    color: white !important;
}
.hero p {
    margin: 0;
    opacity: 0.9;
    font-size: 0.95rem;
}

/* ─── セクションタイトル ─── */
.section-title {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    font-size: 1.1rem;
    font-weight: 700;
    color: #2D2D2D;
    margin: 1.8rem 0 0.8rem 0;
    padding-bottom: 0.5rem;
    border-bottom: 3px solid;
    border-image: linear-gradient(90deg, #FF6B9D, #C45EBD) 1;
}

/* ─── カード ─── */
.card {
    background: white;
    border-radius: 16px;
    padding: 1.2rem 1.5rem;
    box-shadow: 0 2px 12px rgba(0,0,0,0.07);
    border: 1px solid #FFE4EF;
    margin-bottom: 0.8rem;
}

/* ─── ボタン全般 ─── */
.stButton > button {
    border-radius: 12px !important;
    font-weight: 600 !important;
    transition: all 0.2s ease !important;
}
.stButton > button:hover {
    transform: translateY(-1px);
    box-shadow: 0 4px 12px rgba(255,107,157,0.35) !important;
}

/* ─── 生成ボタン ─── */
div[data-testid="stButton"] > button[kind="primary"] {
    background: linear-gradient(135deg, #FF6B9D, #C45EBD) !important;
    border: none !important;
    color: white !important;
    padding: 0.6rem 1.5rem !important;
    font-size: 1rem !important;
    letter-spacing: 0.3px;
    box-shadow: 0 4px 15px rgba(255,107,157,0.4) !important;
}

/* ─── サイドバー ─── */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #FFF0F8 0%, #F5EEFF 100%) !important;
    border-right: 1px solid #FFD6E8 !important;
}
[data-testid="stSidebar"] .stMarkdown h2,
[data-testid="stSidebar"] .stMarkdown h3 {
    color: #C45EBD;
}

/* ─── expander ─── */
[data-testid="stExpander"] {
    border: 1px solid #FFD6E8 !important;
    border-radius: 12px !important;
    overflow: hidden;
    margin-bottom: 0.5rem !important;
    background: white;
}
[data-testid="stExpander"] summary {
    font-weight: 600;
    color: #C45EBD;
}

/* ─── 入力フィールド ─── */
input, textarea, select {
    border-radius: 10px !important;
}

/* ─── multiselect タグ ─── */
[data-baseweb="tag"] {
    border-radius: 20px !important;
    background-color: #FFE4EF !important;
    color: #C45EBD !important;
}

/* ─── success ─── */
[data-testid="stAlert"][data-type="success"] {
    border-radius: 12px !important;
    border-left: 4px solid #4CAF50 !important;
}

/* ─── dataframe ─── */
[data-testid="stDataFrame"] {
    border-radius: 12px !important;
    overflow: hidden;
    box-shadow: 0 2px 12px rgba(0,0,0,0.07);
}

/* ─── 凡例バッジ ─── */
.badge {
    display: inline-block;
    padding: 2px 10px;
    border-radius: 20px;
    font-size: 0.82rem;
    font-weight: 600;
    margin-right: 4px;
}

/* ─── 区切り線 ─── */
hr { border: none; border-top: 1px solid #FFD6E8; margin: 1.5rem 0; }
</style>
""", unsafe_allow_html=True)


# ── ヒーローバナー ─────────────────────────────────────────────────────────────
st.markdown("""
<div class="hero">
  <h1>🌸 シフトかんたん生成</h1>
  <p>スタッフ設定・希望シフトを入力して、ワンクリックでシフト表を自動作成できます。</p>
</div>
""", unsafe_allow_html=True)


# ── エラーメッセージの日本語変換 ─────────────────────────────────────────────
def _show_friendly_error(raw: str) -> None:
    """技術的なエラーメッセージをユーザー向けの日本語に変換して表示する。"""
    import re

    # ── 生成不能（ソルバー失敗）────────────────────────────────────────────
    if "Shift generation failed" in raw or "solver status" in raw:
        hints: list[str] = []
        if "最低限必要な勤務数" in raw or "minimum_assignments" in raw.lower():
            hints.append("スタッフ人数に対して、日勤・当直の必要人数が多すぎます。必要人数を減らすか、スタッフを追加してください。")
        if "DAY + NIGHT + AFTER_NIGHT" in raw or "休み要員を確保" in raw:
            hints.append("1日に必要なスタッフ数がスタッフ総数に近すぎます。スタッフを追加するか、必要人数を減らしてください。")
        if "NIGHT 希望が必要" in raw or "具体的な希望日がありません" in raw:
            hints.append("「日にち指定」が ON のスタッフに当直リクエストが設定されていません。シフトリクエストに当直日を追加してください。")
        if "追加診断はありません" in raw and not hints:
            hints.append("設定の組み合わせでシフトが組めませんでした。スタッフの許可シフトや人数設定を見直してください。")

        hint_html = "".join(f"<li>{h}</li>" for h in hints) if hints else "<li>スタッフ設定・必要人数・リクエストの内容を見直してください。</li>"
        st.markdown(f"""
<div style="background:#FFF3F3; border-left:4px solid #E53935; border-radius:12px;
     padding:1rem 1.2rem; margin:0.5rem 0;">
    <div style="font-weight:700; color:#C62828; font-size:1rem;">😢 シフト表を作れませんでした</div>
    <div style="color:#555; font-size:0.9rem; margin-top:0.5rem;">
        入力内容の組み合わせでは、条件を満たすシフトが見つかりませんでした。<br>
        以下を確認してみてください：
        <ul style="margin-top:0.4rem;">{hint_html}</ul>
    </div>
</div>
""", unsafe_allow_html=True)
        return

    # ── 個別の英語メッセージを日本語に変換 ────────────────────────────────
    PATTERNS: list[tuple[str, str]] = [
        (r"(.+) has disallowed shift (.+) on day (\d+)",
         lambda m: f"スタッフ {m[1]} の {m[3]} 日目に、許可されていないシフト「{SHIFT_JP.get(m[2], m[2])}」が割り当てられています。"),
        (r"(.+) has SUB_OFF on a weekend at day (\d+)",
         lambda m: f"スタッフ {m[1]} の {m[2]} 日目（週末）に代休は設定できません。"),
        (r"(.+) has AFTER_NIGHT without previous NIGHT on day (\d+)",
         lambda m: f"スタッフ {m[1]} の {m[2]} 日目：明けは前日が当直でないと設定できません。"),
        (r"(.+) is missing AFTER_NIGHT after NIGHT on day (\d+)",
         lambda m: f"スタッフ {m[1]} の {m[2]} 日目：当直の翌日は明けにする必要があります。"),
        (r"(.+) is missing OFF two days after NIGHT on day (\d+)",
         lambda m: f"スタッフ {m[1]} の {m[2]} 日目：当直の2日後は休みにする必要があります。"),
        (r"(.+) does not satisfy the request on day (\d+)",
         lambda m: f"スタッフ {m[1]} の {m[2]} 日目のシフトリクエストが反映されていません。"),
        (r"(.+) exceeds max_consecutive_days=(\d+)",
         lambda m: f"スタッフ {m[1]} が最大連続勤務日数（{m[2]}日）を超えています。"),
        (r"(.+) has inconsistent SUB_OFF count",
         lambda m: f"スタッフ {m[1]} の代休数が、週末勤務数と一致していません。"),
        (r"(.+) is missing consecutive holidays",
         lambda m: f"スタッフ {m[1]} に連続休暇が取れていません。「連続休暇の最低回数」を下げるか、設定を見直してください。"),
        (r"(.+) exceeds the monthly limit for (.+)",
         lambda m: f"スタッフ {m[1]} が「{SHIFT_JP.get(m[2], m[2])}」の月間上限を超えています。"),
        (r"Day (\d+) has an invalid DAY count",
         lambda m: f"{m[1]} 日目の日勤人数が必要人数と一致しません。"),
        (r"Day (\d+) has an invalid NIGHT count",
         lambda m: f"{m[1]} 日目の当直人数が必要人数と一致しません。"),
        (r"Unknown staff_id in request: (.+)",
         lambda m: f"リクエストに存在しないスタッフID「{m[1]}」が指定されています。"),
        (r"Request .+ is outside the target month",
         lambda _: "リクエストの日付が対象月の範囲外です。"),
    ]

    friendly: str | None = None
    for pattern, builder in PATTERNS:
        m = re.search(pattern, raw)
        if m:
            friendly = builder(m.groups())
            break

    if friendly:
        msg = friendly
    else:
        # 解析できなかった場合も技術的な内容は見せない
        msg = "設定内容に問題があり、シフト表を生成できませんでした。スタッフ設定・必要人数・リクエストを見直してください。"

    st.markdown(f"""
<div style="background:#FFF3F3; border-left:4px solid #E53935; border-radius:12px;
     padding:1rem 1.2rem; margin:0.5rem 0;">
    <div style="font-weight:700; color:#C62828; font-size:1rem;">⚠️ シフト設定に問題があります</div>
    <div style="color:#555; font-size:0.9rem; margin-top:0.4rem;">{msg}</div>
</div>
""", unsafe_allow_html=True)


# ── セッション初期化 ──────────────────────────────────────────────────────────
def _default_staff_list() -> list[dict]:
    return [
        {
            "id": s.staff_id,
            "type": s.staff_type,
            "allowed_shifts": list(s.allowed_shifts),
            "max_consecutive": s.max_consecutive_days,
            "max_night": s.max_monthly_shifts.get(SHIFT_NIGHT, None),
            "requires_specific": s.requires_specific_dates,
            "notes": s.notes,
        }
        for s in DEFAULT_CONFIG.staff_profiles
    ]

if "staff_list" not in st.session_state:
    st.session_state["staff_list"] = _default_staff_list()
if "requests_list" not in st.session_state:
    st.session_state["requests_list"] = []
if "last_result" not in st.session_state:
    st.session_state["last_result"] = None


# ── サイドバー ────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("### 📅 対象年月")
    year  = st.number_input("年", min_value=2020, max_value=2035, value=datetime.now().year, step=1)
    month = st.selectbox("月", list(range(1, 13)), index=datetime.now().month - 1,
                         format_func=lambda m: f"{m}月")

    st.markdown("---")
    st.markdown("### 🔢 必要人数")
    day_required = st.number_input(
        "☀️ 日勤（日勤）", min_value=1, max_value=10,
        value=DEFAULT_CONFIG.shift_types[SHIFT_DAY].required_nurses,
        help="1日あたりの日勤スタッフ必要人数",
    )
    night_required = st.number_input(
        "🌙 当直", min_value=1, max_value=10,
        value=DEFAULT_CONFIG.shift_types[SHIFT_NIGHT].required_nurses,
        help="1日あたりの当直スタッフ必要人数",
    )

    st.markdown("---")
    st.markdown("### ⚙️ その他")
    mandatory_holidays = st.number_input(
        "連続休暇の最低回数/月", min_value=0, max_value=5,
        value=DEFAULT_CONFIG.mandatory_consecutive_holidays_per_month,
        help="1ヶ月に最低何回の連続休暇（2日以上連続）が必要か",
    )

    st.markdown("---")
    st.markdown("""
    <div style="font-size:0.8rem; color:#999; text-align:center; padding-top:0.5rem;">
    🌸 シフトかんたん生成<br>Powered by OR-Tools
    </div>
    """, unsafe_allow_html=True)


# ── スタッフ設定 ──────────────────────────────────────────────────────────────
st.markdown('<div class="section-title">👥 スタッフ設定</div>', unsafe_allow_html=True)

staff_list: list[dict] = st.session_state["staff_list"]
staff_icons = ["👩‍⚕️", "👨‍⚕️", "🧑‍⚕️", "👩‍⚕️", "👨‍⚕️", "🧑‍⚕️", "👩‍⚕️", "👨‍⚕️"]

for idx, staff in enumerate(staff_list):
    icon = staff_icons[idx % len(staff_icons)]
    label = f"{icon}  {staff['id'] or '（ID未入力）'}　｜　{staff['type']}　｜　最大{staff['max_consecutive']}連勤"
    with st.expander(label, expanded=False):
        c1, c2, c3 = st.columns([1, 1, 2])
        with c1:
            staff["id"] = st.text_input("スタッフID", value=staff["id"], key=f"sid_{idx}",
                                         placeholder="例: A, B, 田中")
            staff["type"] = st.selectbox("タイプ", ["常勤", "非常勤", "パート"],
                                          index=["常勤","非常勤","パート"].index(staff["type"]) if staff["type"] in ["常勤","非常勤","パート"] else 0,
                                          key=f"stype_{idx}")
        with c2:
            staff["max_consecutive"] = st.number_input(
                "最大連続勤務日数", min_value=1, max_value=31,
                value=int(staff["max_consecutive"]), key=f"smaxc_{idx}",
            )
            max_night_val = int(staff["max_night"]) if staff["max_night"] else 0
            max_night_input = st.number_input(
                "月最大当直回数（0=無制限）", min_value=0, max_value=31,
                value=max_night_val, key=f"smaxn_{idx}",
            )
            staff["max_night"] = max_night_input if max_night_input > 0 else None
        with c3:
            current_jp = [SHIFT_JP[s] for s in staff["allowed_shifts"] if s in SHIFT_JP]
            selected_jp = st.multiselect(
                "🔖 許可シフト（複数選択可）",
                options=SHIFT_JP_OPTIONS,
                default=current_jp,
                key=f"sshifts_{idx}",
            )
            staff["allowed_shifts"] = [JP_TO_CODE[j] for j in selected_jp]
            staff["requires_specific"] = st.checkbox(
                "📌 当直を指定日のみに限定する",
                value=bool(staff["requires_specific"]),
                key=f"sreq_{idx}",
            )
        staff["notes"] = st.text_input("📝 備考", value=staff.get("notes", ""), key=f"snotes_{idx}",
                                        placeholder="メモがあれば入力")

        col_del, _ = st.columns([1, 4])
        with col_del:
            if st.button("このスタッフを削除", key=f"sdel_{idx}", type="secondary"):
                staff_list.pop(idx)
                st.rerun()

col_radd2, _ = st.columns([1, 5])
with col_radd2:
    if st.button("➕  スタッフを追加", use_container_width=True):
        staff_list.append({
            "id": "", "type": "常勤",
            "allowed_shifts": [SHIFT_OFF, SHIFT_DAY],
            "max_consecutive": 4,
            "max_night": None,
            "requires_specific": False,
            "notes": "",
        })
        st.rerun()

st.session_state["staff_list"] = staff_list


# ── シフトリクエスト ──────────────────────────────────────────────────────────
st.markdown('<div class="section-title">📋 シフトリクエスト</div>', unsafe_allow_html=True)
st.caption("特定のスタッフに特定の日のシフトを希望させる場合に追加してください。")

requests_list: list[dict] = st.session_state["requests_list"]
staff_ids = [s["id"] for s in staff_list if s["id"].strip()]

if requests_list:
    for idx, req in enumerate(requests_list):
        with st.container():
            c1, c2, c3, c4 = st.columns([2, 2, 2, 1])
            with c1:
                sid_options = staff_ids if staff_ids else [""]
                sid_default = req["staff_id"] if req["staff_id"] in sid_options else sid_options[0]
                req["staff_id"] = st.selectbox("👤 スタッフ", sid_options,
                                                index=sid_options.index(sid_default), key=f"rsid_{idx}")
            with c2:
                req["date"] = st.text_input("📅 日付", value=req.get("date", ""),
                                             key=f"rdate_{idx}", placeholder="例: 2026-04-10")
            with c3:
                current_jp = SHIFT_JP.get(req.get("shift_code", SHIFT_NIGHT), SHIFT_JP[SHIFT_NIGHT])
                selected_jp = st.selectbox("🔖 シフト", SHIFT_JP_OPTIONS,
                                           index=SHIFT_JP_OPTIONS.index(current_jp), key=f"rshift_{idx}")
                req["shift_code"] = JP_TO_CODE[selected_jp]
            with c4:
                st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
                if st.button("削除", key=f"rdel_{idx}"):
                    requests_list.pop(idx)
                    st.rerun()
else:
    st.markdown("""
    <div style="text-align:center; padding: 1.5rem; background:#FFF0F8; border-radius:12px;
         border: 2px dashed #FFB3D1; color:#C45EBD; margin-bottom:0.8rem;">
        📭 リクエストはまだありません<br>
        <small style="color:#aaa">下のボタンから追加できます</small>
    </div>
    """, unsafe_allow_html=True)

col_radd, _ = st.columns([1, 5])
with col_radd:
    if st.button("➕  リクエストを追加", use_container_width=True):
        requests_list.append({
            "staff_id": staff_ids[0] if staff_ids else "",
            "date": "",
            "shift_code": SHIFT_NIGHT,
        })
        st.rerun()

st.session_state["requests_list"] = requests_list


# ── 生成ボタン ────────────────────────────────────────────────────────────────
st.markdown("<hr>", unsafe_allow_html=True)
col_btn, col_info, _ = st.columns([2, 3, 2])
with col_btn:
    generate = st.button("🌸  シフト表を生成する", type="primary", use_container_width=True)
with col_info:
    st.markdown(f"""
    <div style="padding:0.5rem 0; color:#888; font-size:0.9rem;">
    📅 対象：<b>{int(year)}年{int(month)}月</b>　
    👥 スタッフ：<b>{len(staff_list)}名</b>　
    📋 リクエスト：<b>{len(requests_list)}件</b>
    </div>
    """, unsafe_allow_html=True)


if generate:
    errors: list[str] = []

    staff_profiles: list[StaffProfile] = []
    for s in staff_list:
        sid = s["id"].strip()
        if not sid:
            errors.append("IDが空のスタッフがいます。")
            continue
        if not s["allowed_shifts"]:
            errors.append(f"スタッフ {sid}: 許可シフトが選択されていません。")
            continue
        max_monthly: dict[str, int] = {}
        if s["max_night"]:
            max_monthly[SHIFT_NIGHT] = int(s["max_night"])
        staff_profiles.append(StaffProfile(
            staff_id=sid,
            staff_type=s["type"],
            allowed_shifts=tuple(s["allowed_shifts"]),
            max_consecutive_days=int(s["max_consecutive"]),
            max_monthly_shifts=max_monthly,
            requires_specific_dates=bool(s["requires_specific"]),
            notes=s.get("notes", ""),
        ))

    shift_requests: list[ShiftRequest] = []
    for r in requests_list:
        if not r["staff_id"] or not r["date"]:
            continue
        try:
            datetime.strptime(r["date"], "%Y-%m-%d")
        except ValueError:
            errors.append(f"日付の形式が正しくありません → {r['date']}（例: 2026-04-10）")
            continue
        shift_requests.append(ShiftRequest(
            staff_id=r["staff_id"],
            date=r["date"],
            requested_shift=r["shift_code"],
        ))

    if errors:
        for e in errors:
            st.error(e)
        st.stop()
    if not staff_profiles:
        st.error("スタッフが1名も登録されていません。")
        st.stop()

    config = SchedulingConfig(
        hospital_name=DEFAULT_CONFIG.hospital_name,
        department=DEFAULT_CONFIG.department,
        shift_types={
            SHIFT_DAY:         ShiftType(SHIFT_DAY,         "日勤", "08:30-17:00", required_nurses=int(day_required)),
            SHIFT_NIGHT:       ShiftType(SHIFT_NIGHT,       "当直", "16:30-09:00", required_nurses=int(night_required)),
            SHIFT_AFTER_NIGHT: ShiftType(SHIFT_AFTER_NIGHT, "明け"),
            SHIFT_OFF:         ShiftType(SHIFT_OFF,         "休み"),
            SHIFT_SUB_OFF:     ShiftType(SHIFT_SUB_OFF,     "代休"),
        },
        staff_profiles=tuple(staff_profiles),
        mandatory_consecutive_holidays_per_month=int(mandatory_holidays),
        reward_shift=DEFAULT_CONFIG.reward_shift,
        create_after_requests=DEFAULT_CONFIG.create_after_requests,
        shift_requests=tuple(shift_requests),
    )

    requests_tuple = resolve_requests(config, int(year), int(month), [])

    with st.spinner("✨ シフトを最適化中…（最大30秒）"):
        try:
            schedule = build_schedule(config, int(year), int(month), requests_tuple)
            validate_schedule(schedule, config, int(year), int(month), requests_tuple)
        except (RuntimeError, ValueError) as e:
            _show_friendly_error(str(e))
            st.stop()

    days_in_month = calendar.monthrange(int(year), int(month))[1]
    col_names = [
        f"{d}({WEEKDAY_LABELS[calendar.weekday(int(year), int(month), d)]})"
        for d in range(1, days_in_month + 1)
    ]
    result_rows = []
    for staff in config.staff_profiles:
        labels = [SHIFT_LABELS[s] for s in schedule[staff.staff_id]]
        result_rows.append({"スタッフ": staff.staff_id, **dict(zip(col_names, labels))})

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([config.hospital_name, config.department, f"{year}-{month:02d}"])
    writer.writerow(["スタッフ"] + col_names)
    for staff in config.staff_profiles:
        labels = [SHIFT_LABELS[s] for s in schedule[staff.staff_id]]
        writer.writerow([staff.staff_id] + labels)

    st.session_state["last_result"] = {
        "year": int(year),
        "month": int(month),
        "col_names": col_names,
        "result_rows": result_rows,
        "csv_bytes": buf.getvalue().encode("utf-8-sig"),
        "staff_count": len(config.staff_profiles),
    }


# ── 結果表示 ──────────────────────────────────────────────────────────────────
def _color_cell(val: str) -> str:
    bg = SHIFT_COLORS.get(val, "")
    return f"background-color: {bg}; text-align: center; font-weight: 600;" if bg else "text-align: center;"

result = st.session_state.get("last_result")
if result:
    yr, mo = result["year"], result["month"]
    result_df = pd.DataFrame(result["result_rows"]).set_index("スタッフ")

    st.markdown("<hr>", unsafe_allow_html=True)

    # 成功バナー
    st.markdown(f"""
    <div style="background: linear-gradient(135deg, #56ab2f, #a8e063);
         border-radius: 16px; padding: 1rem 1.5rem; color: white;
         box-shadow: 0 4px 15px rgba(86,171,47,0.3); margin-bottom: 1rem;">
        <div style="font-size:1.2rem; font-weight:800;">
            ✅ {yr}年{mo}月のシフト表が完成しました！
        </div>
        <div style="opacity:0.9; font-size:0.9rem; margin-top:0.2rem;">
            {result['staff_count']}名・{len(result['col_names'])}日分のシフトを最適化しました
        </div>
    </div>
    """, unsafe_allow_html=True)

    # 凡例
    badges_html = "".join(
        f'<span class="badge" style="color:{SHIFT_BADGE_COLORS[code][0]}; background:{SHIFT_BADGE_COLORS[code][1]};">'
        f'{SHIFT_LABELS[code]} {jp}</span>'
        for code, jp in SHIFT_JP.items()
    )
    st.markdown(
        f'<div style="margin-bottom:0.8rem; font-size:0.9rem;"><b>凡例：</b> {badges_html}</div>',
        unsafe_allow_html=True,
    )

    st.dataframe(
        result_df.style.map(_color_cell),
        use_container_width=True,
        height=min(80 + 38 * result["staff_count"], 520),
    )

    col_dl, col_tip, _ = st.columns([2, 3, 2])
    with col_dl:
        st.download_button(
            label="💾  CSVをダウンロード",
            data=result["csv_bytes"],
            file_name=f"schedule_{yr}_{mo:02d}.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with col_tip:
        st.markdown(
            '<div style="color:#aaa; font-size:0.82rem; padding-top:0.7rem;">'
            '📊 Excel で開く場合は UTF-8 BOM 付きで保存されています</div>',
            unsafe_allow_html=True,
        )
