# app.py
from __future__ import annotations
from pathlib import Path
import pandas as pd
import streamlit as st
import re

from searchsong import (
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

# ------------------------------
# Query utils
# ------------------------------
def normalize_query(s: str) -> str: # Bỏ ký tự vô hình, gom khoảng trắng.
    s = (s or "")
    s = s.replace("\u200b", "").replace("\ufeff", "")
    s = re.sub(r"\s+", " ", s)
    return s.strip()

def is_valid_query(s: str) -> bool:
    s = normalize_query(s)
    # Hợp lệ nếu có ít nhất 1 chữ hoặc số Unicode
    return any(ch.isalnum() for ch in s)

def sanitize_for_search(s: str) -> str:
    s = normalize_query(s)
    s = re.sub(r"[^\w\s]", " ", s, flags=re.UNICODE)  # biến input nhiễu thành chuỗi sạch
    s = re.sub(r"\s+", " ", s).strip()
    return s

# Heuristic nghiêm ngặt hơn: lọc các truy vấn “vô nghĩa”
VI_EN_COMMON = {
    # VI phổ biến
    "nhac", "nhạc", "bai", "bài", "ca", "sĩ", "ca sĩ", "nhacsi", "nhạc sĩ",
    "tinh", "tình", "yeu", "yêu", "buon", "buồn", "vui", "co", "cô", "don", "đơn",
    "co don", "cô đơn", "that", "thất", "vong", "vọng", "nho", "nhớ", "thuong", "thương",
    "chia", "tay", "chia tay", "phuong", "phương", "mua", "mưa", "dem", "đêm",
    "ballad", "rap", "rock", "remix", "cover", "chill", "lofi",
    "hoc", "học", "tap", "tập", "trung", "tập trung", "lam", "làm", "viec", "việc",
    "nhac tre", "nhạc trẻ", "bolero", "ost",
    # EN/acronym/genre hay gặp
    "music", "song", "songs", "love", "sad", "happy", "focus", "study", "sleep", "rain",
    "kpop", "vpop", "usuk", "edm", "dj", "mv", "hiphop", "hip hop", "bts", "exo", "snsd"
}

VI_VOWELS = set(list(
    "aeiouyAEIOUY"
    "ăâđêôơư"
    "áàảãạắằẳẵặấầẩẫậéèẻẽẹếềểễệ"
    "íìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ"
))

def has_vowel(token: str) -> bool:
    return any(ch in VI_VOWELS for ch in token)

def meaningful_token(t: str) -> bool:
    if len(t) < 2:
        return False
    if t in VI_EN_COMMON:
        return True
    if has_vowel(t):
        return True
    if t.isdigit() and len(t) >= 2:
        return True
    return False

def is_semantic_query(s: str) -> bool:
    """
    True nếu:
      - Có >= 2 token có nghĩa,
      - Tỷ lệ token có nghĩa >= 50% trên tổng token dài >= 2,
      - Có ít nhất 1 token có nghĩa dài >= 3.
    """
    if not s:
        return False
    tokens = [t for t in re.split(r"\s+", s.lower()) if t]
    long_tokens = [t for t in tokens if len(t) >= 2]
    if not long_tokens:
        return False
    m = [t for t in long_tokens if meaningful_token(t)]
    if len(m) >= 2 and len(m) >= len(long_tokens) * 0.5 and any(len(t) >= 3 for t in m):
        return True
    return False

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
    # 1) Kiểm tra đã khởi tạo dữ liệu chưa
    if not st.session_state.initialized:
        st.warning("Hệ thống chưa sẵn sàng. Vui lòng kiểm tra dữ liệu songs.json.")
        st.stop()

    # 2) Lấy và kiểm tra truy vấn
    q_raw = normalize_query(st.session_state[query_key])
    if not is_valid_query(q_raw):
        st.info("Vui lòng nhập truy vấn hợp lệ.")
        st.stop()

    # 2.1) Sanitize & Heuristic nghiêm ngặt
    q_preview = sanitize_for_search(q_raw)
    if not is_semantic_query(q_preview):
        st.info("Không có kết quả phù hợp.")
        st.stop()

    # 2.2) Lưu truy vấn gần nhất
    st.session_state.last_query = q_raw

    # 3) Gọi search (kèm spinner để UX mượt hơn)
    q = q_preview
    try:
        with st.spinner("Đang tìm bài hát..."):
            if mode_key == "description":
                results = search_by_description(q, top_k=top_k)
            elif mode_key == "story":
                results = search_by_story(q, top_k=top_k)
            else:
                results = search_by_purpose(q, top_k=top_k)
    except Exception as e:
        st.error(f"Có lỗi khi tìm kiếm: {e}")
        st.stop()

    # 4) Hiển thị kết quả
    if not results:
        st.info("Không có kết quả phù hợp.")
    else:
        st.markdown(f"### Kết quả ({len(results)})")
        df = pd.DataFrame(results)
        render_result_cards(df, focus_field=mode_key)
