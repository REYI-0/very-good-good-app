import hmac
from datetime import datetime

import cv2
import numpy as np
import pandas as pd
import requests
import streamlit as st
from streamlit_qrcode_scanner import qrcode_scanner

st.set_page_config(page_title="학교축제 출석확인 관리자앱", page_icon="✅", layout="centered")

try:
    API_URL = st.secrets["APPS_SCRIPT_URL"]
    API_KEY = st.secrets["APP_SHARED_KEY"]
    ADMIN_PASSWORD = st.secrets["ADMIN_PASSWORD"]
except Exception:
    st.error("Secrets 설정이 없습니다. APPS_SCRIPT_URL, APP_SHARED_KEY, ADMIN_PASSWORD를 넣어 주세요.")
    st.stop()


def call_api(action: str, **payload) -> dict:
    """Apps Script 웹앱에 요청을 보내고 결과(JSON)를 돌려받는다."""
    try:
        res = requests.post(API_URL, json={"key": API_KEY, "action": action, **payload}, timeout=20)
        res.raise_for_status()
        return res.json()
    except (requests.RequestException, ValueError):
        return {"ok": False, "message": "서버에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요."}


# ---------- 세션 상태 ----------
for k, v in {"authed": False, "last_scan": None, "result": None, "log": []}.items():
    st.session_state.setdefault(k, v)


def check_in(token: str) -> None:
    """QR 토큰으로 입장 처리하고 결과를 세션에 저장한다. (버튼 없이 자동 실행)"""
    token = (token or "").strip()
    if not token:
        return
    res = call_api("checkin", token=token)
    st.session_state.result = res
    v = res.get("visitor") or {}
    status = "입장" if res.get("ok") else ("중복" if res.get("already") else "실패")
    st.session_state.log.insert(0, {
        "시각": datetime.now().strftime("%H:%M:%S"), "결과": status,
        "이름": v.get("name", "-"), "학교": v.get("school", "-"),
    })
    del st.session_state.log[20:]  # 최근 20건만 보관


def on_manual_input() -> None:
    """QR 리더기(키보드 입력 방식)로 읽거나 직접 입력 후 Enter 시 자동 처리."""
    check_in(st.session_state.manual)
    st.session_state.manual = ""


def show_result() -> None:
    res = st.session_state.result
    if not res:
        st.info("QR코드를 비추면 자동으로 입장 처리됩니다.")
        return
    v = res.get("visitor") or {}
    detail = f"**{v.get('name', '')}** · {v.get('school', '')} · {v.get('purpose', '')}  \n입장일시: {v.get('checkin_time', '')}"
    if res.get("ok"):
        st.success(f"✅ {res['message']}  \n{detail}")
    elif res.get("already"):
        st.warning(f"⚠️ {res['message']}  \n{detail}")
    else:
        st.error(f"❌ {res.get('message', '처리에 실패했습니다.')}")


# ---------- 로그인 ----------
st.title("✅ 학교축제 출석확인 관리자앱")

if not st.session_state.authed:
    with st.form("login"):
        pw = st.text_input("관리자 비밀번호", type="password")
        if st.form_submit_button("로그인", type="primary"):
            if hmac.compare_digest(pw, ADMIN_PASSWORD):
                st.session_state.authed = True
                st.rerun()
            st.error("비밀번호가 올바르지 않습니다.")
    st.stop()

page = st.radio("메뉴", ["QR 출석 확인", "방문자 통계"], horizontal=True, label_visibility="collapsed")

# ---------- QR 출석 확인 ----------
if page == "QR 출석 확인":
    method = st.radio("인식 방법", ["실시간 카메라", "QR 리더기·직접 입력", "사진 촬영"], horizontal=True)

    if method == "실시간 카메라":
        st.caption("카메라 권한을 허용한 뒤 방문자의 QR코드를 비춰 주세요.")
        scanned = qrcode_scanner(key="scanner")
        # 같은 QR이 연속으로 반복 인식되면 한 번만 처리
        if scanned and scanned != st.session_state.last_scan:
            st.session_state.last_scan = scanned
            check_in(scanned)

    elif method == "QR 리더기·직접 입력":
        st.caption("입력칸을 클릭한 상태에서 QR 리더기로 찍으면 자동 처리됩니다.")
        st.text_input("QR 토큰", key="manual", on_change=on_manual_input)

    else:
        photo = st.camera_input("QR코드를 화면 가운데에 두고 촬영하세요")
        if photo is not None and photo.file_id != st.session_state.last_scan:
            st.session_state.last_scan = photo.file_id
            img = cv2.imdecode(np.frombuffer(photo.getvalue(), np.uint8), cv2.IMREAD_COLOR)
            text, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
            if text:
                check_in(text)
            else:
                st.session_state.result = {"ok": False, "message": "QR코드를 인식하지 못했습니다. 다시 촬영해 주세요."}

    show_result()

    if st.session_state.log:
        st.subheader("최근 처리 기록")
        st.dataframe(pd.DataFrame(st.session_state.log), hide_index=True)

# ---------- 방문자 통계 ----------
else:
    if st.button("🔄 새로고침"):
        st.rerun()
    with st.spinner("통계를 불러오는 중..."):
        s = call_api("stats")
    if not s.get("ok"):
        st.error(s.get("message", "통계를 불러오지 못했습니다."))
    else:
        c1, c2, c3 = st.columns(3)
        c1.metric("사전 등록", f"{s['total']}명")
        c2.metric("입장 완료", f"{s['checked_in']}명")
        c3.metric("미입장", f"{s['not_checked_in']}명")
        if s["total"]:
            st.progress(s["checked_in"] / s["total"], text=f"입장률 {s['checked_in'] / s['total']:.0%}")

        st.subheader("방문 목적별 등록 인원")
        df = pd.DataFrame(s["by_purpose"]).set_index("방문목적")
        st.bar_chart(df, horizontal=True)
        st.dataframe(df)

with st.sidebar:
    if st.button("로그아웃"):
        st.session_state.authed = False
        st.rerun()
