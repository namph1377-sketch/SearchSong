# app.py
from __future__ import annotations
from pathlib import Path
import pandas as pd
import streamlit as st
import re

from finalsearchsong import (
    _ensure_initialized,
    search_by_description,
    search_by_story,
    search_by_purpose,
)

# Page config
st.set_page_config(
    page_title="TÌM BÀI HÁT",
    page_icon="🎵",
    layout="wide",
    menu_items={"About": "Ứng dụng tìm bài hát theo cảm xúc, câu chuyện, mục đích."},
)

# ------------------------------
# Global session state
# ------------------------------
if "initialized" not in st.session_state:
    st.session_state.initialized = False
if "last_query" not in st.session_state:
    st.session_state.last_query = ""

# ------------------------------
# Custom CSS
# ------------------------------
st.markdown(
    """
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap');
        html, body, [class*="css"] { font-family: 'Inter', system-ui, -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif; }

        /* Hero header */
        .hero {
            background: linear-gradient(135deg, #eef2ff 0%, #f5f3ff 45%, #fff7ed 100%);
            border: 1px solid #e6e8f0;
            border-radius: 18px;
            padding: 20px 22px;
            box-shadow: 0 8px 24px rgba(17, 24, 39, 0.06);
            margin-bottom: 14px;
        }
        .hero-title {
            font-weight: 900;
            font-size: 34px;
            line-height: 1.1;
            margin: 0;
            letter-spacing: -0.02em;
            background: linear-gradient(90deg, #111827 0%, #334155 35%, #4f46e5 65%, #111827 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }
        .hero-sub {
            color: #4b5563;
            font-size: 15px;
            margin-top: 6px;
        }

        /* Cards */
        .pro-card {
            background: white;
            border: 1px solid #eef2f7;
            border-radius: 16px;
            padding: 1rem;
            box-shadow: 0 1px 2px rgba(0,0,0,0.04);
            transition: box-shadow .2s ease, transform .1s ease;
        }
        .pro-card:hover { box-shadow: 0 6px 18px rgba(0,0,0,0.06); transform: translateY(-1px); }
        .badge { display:inline-block; padding:.15rem .5rem; border-radius:999px; background:#f3f4f6; border:1px solid #e5e7eb; font-size:.78rem; margin-right:.35rem; }

        /* 🔹 Chỉnh tên bài hát */
        .title {
            font-weight: 800;
            font-size: 1.3rem;
            letter-spacing:-0.01em;
            color: #1e3a8a;
        }

        .meta { color:#6b7280; font-size:.9rem; }
        .divider { height:1px; background:#eef2f7; margin:.6rem 0; }
        .rank { color:#6b7280; font-weight:600; margin-right:.5rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ------------------------------
# Helper: initialize once
# ------------------------------
def ensure_ready(rebuild: bool = False) -> tuple[bool, str | None]:
    """
    Luôn bắt buộc sử dụng 'songs.json' trong thư mục hiện tại.
    Không cho phép truyền file khác.
    """
    try:
        target = "songs.json"
        _ensure_initialized(data=target, rebuild_index=rebuild)
        st.session_state.initialized = True
        return True, None
    except Exception as e:
        st.session_state.initialized = False
        return False, str(e)

# 🔧 Khởi tạo dữ liệu (luôn dùng songs.json, nếu thiếu thì báo lỗi)
if not st.session_state.initialized:
    ok, err = ensure_ready(rebuild=False)
    if not ok:
        st.error(f"Không thể khởi tạo hệ thống: {err}. Vui lòng đảm bảo có file songs.json trong thư mục ứng dụng.")

def normalize_query(s: str) -> str:
    s = (s or "")
    s = s.replace("\u200b", "").replace("\ufeff", "")
    s = re.sub(r"\s+", " ", s)
    return s.strip()

# ------------------------------
# Sidebar: Ảnh trang trí
# ------------------------------
with st.sidebar:
    img_path = Path(__file__).with_name("sidebar.jpg")
    if img_path.exists():
        st.image(str(img_path), use_container_width=True)
    else:
        st.markdown(
            """
            <div style="border-radius:16px;border:1px solid #eee;padding:12px;
                        background:linear-gradient(135deg,#eef2ff,#fff7ed);text-align:center;">
                <div style="font-size:48px;">🎵</div>
                <div style="font-weight:700;">TÌM BÀI HÁT</div>
                <div style="color:#6b7280;font-size:13px;">Kết nối cảm xúc, câu chuyện, mục đích</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

# ------------------------------
# Header
# ------------------------------
with st.container():
    st.markdown(
        """
        <div class="hero">
            <h1 class="hero-title">🎵 TÌM BÀI HÁT</h1>
            <div class="hero-sub">
                Tìm bài hát theo <b>cảm xúc</b>, <b>câu chuyện</b> hoặc <b>mục đích</b>. 
                Gõ vài từ khóa để hệ thống gợi ý.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

# ------------------------------
# Search mode selection
# ------------------------------
st.markdown("#### Chọn tiêu chí tìm kiếm")
mode = st.radio(
    label="",
    options=["Cảm xúc", "Câu chuyện", "Mục đích"],
    index=0,
    horizontal=True,
)
mode_map = {"Cảm xúc": "description", "Câu chuyện": "story", "Mục đích": "purpose"}
mode_key = mode_map[mode]

# ------------------------------
# Query input + submit (form)
# ------------------------------
st.markdown("#### Nhập mô tả để tìm kiếm")
placeholder_map = {
    "description": "Ví dụ: Những bài nhạc buồn da diết…",
    "story": "Ví dụ: Chuyện người đàn ông đối diện với tình yêu tan vỡ…",
    "purpose": "Ví dụ: Nhạc nghe để tập trung học bài…",
}

query_key = f"query_{mode_key}"
if query_key not in st.session_state:
    st.session_state[query_key] = ""

with st.form("search_form", clear_on_submit=False):
    st.text_input(
        label="",
        key=query_key,
        placeholder=placeholder_map[mode_key],
    )
    submitted = st.form_submit_button("🔎 Tìm kiếm", use_container_width=True, type="primary")

# ------------------------------
# Execute search
# ------------------------------
top_k = 10

def render_result_cards(df: pd.DataFrame, focus_field: str):
    for _, row in df.iterrows():
        title = (row.get("title") or "").strip() or "(Không rõ tiêu đề)"
        artist = (row.get("artist") or "").strip()
        composer = (row.get("composer") or "").strip()
        genre = (row.get("genre") or "").strip()
        rank = row.get("rank", "-")

        focus_text = (row.get(focus_field) or "").strip()
        desc = (row.get("description") or "").strip()
        story = (row.get("story") or "").strip()
        purpose = (row.get("purpose") or "").strip()

        st.markdown("<div class='pro-card'>", unsafe_allow_html=True)
        st.markdown(f"<div class='rank'>#{rank}</div>", unsafe_allow_html=True)
        st.markdown(f"<div class='title'>{title}</div>", unsafe_allow_html=True)

        meta_parts = []
        if artist:
            meta_parts.append(f"Ca sĩ: <b>{artist}</b>")
        if composer:
            meta_parts.append(f"Nhạc sĩ: <b>{composer}</b>")
        st.markdown(
            f"<div class='meta'>{' • '.join(meta_parts) if meta_parts else ''}</div>",
            unsafe_allow_html=True,
        )
        if genre:
            st.markdown(f"<span class='badge'>{genre}</span>", unsafe_allow_html=True)

        st.markdown("<div class='divider'></div>", unsafe_allow_html=True)

        label_map = {"description": "Cảm xúc", "story": "Câu chuyện", "purpose": "Mục đích"}
        label = label_map.get(focus_field, "Nội dung")
        if focus_text:
            st.markdown(f"**{label}:** {focus_text}")

        with st.expander("Chi tiết khác"):
            if focus_field == "story":
                st.markdown(f"**Cảm xúc**\n\n{desc or '—'}")
                st.markdown(f"**Mục đích**\n\n{purpose or '—'}")
            elif focus_field == "description":
                st.markdown(f"**Câu chuyện**\n\n{story or '—'}")
                st.markdown(f"**Mục đích**\n\n{purpose or '—'}")
            else:  # purpose
                st.markdown(f"**Cảm xúc**\n\n{desc or '—'}")
                st.markdown(f"**Câu chuyện**\n\n{story or '—'}")

if submitted:
    if not st.session_state.initialized:
        st.warning("Hệ thống chưa sẵn sàng. Vui lòng kiểm tra dữ liệu songs.json.")
    else:
        q = normalize_query(st.session_state[query_key])
        if not q:
            st.warning("Vui lòng nhập truy vấn trước khi tìm kiếm.")
        else:
            try:
                if mode_key == "description":
                    results = search_by_description(q, top_k=top_k)
                elif mode_key == "story":
                    results = search_by_story(q, top_k=top_k)
                else:
                    results = search_by_purpose(q, top_k=top_k)
            except Exception as e:
                st.error(f"Có lỗi khi tìm kiếm: {e}")
                st.stop()

            if not results:
                st.info("Không có kết quả phù hợp.")
            else:
                df = pd.DataFrame(results)
                st.markdown("### Kết quả")
                render_result_cards(df, focus_field=mode_key)
