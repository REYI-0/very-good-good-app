import io

import qrcode
import requests
import streamlit as st

st.set_page_config(page_title="학교축제 방문자 사전등록", page_icon="🎫", layout="centered")

PURPOSES = ["축제 관람", "학생·교직원 가족", "학교 관계자", "초청 및 업무", "공연", "기타"]

try:
    API_URL = st.secrets["APPS_SCRIPT_URL"]
    API_KEY = st.secrets["APP_SHARED_KEY"]
except Exception:
    st.error("Secrets 설정이 없습니다. Streamlit 앱 Settings → Secrets에 APPS_SCRIPT_URL과 APP_SHARED_KEY를 넣어 주세요.")
    st.stop()


def call_api(action: str, **payload) -> dict:
    """Apps Script 웹앱에 요청을 보내고 결과(JSON)를 돌려받는다."""
    try:
        res = requests.post(API_URL, json={"key": API_KEY, "action": action, **payload}, timeout=20)
        res.raise_for_status()
        return res.json()
    except (requests.RequestException, ValueError):
        return {"ok": False, "message": "서버에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요."}


def make_qr(token: str) -> bytes:
    """QR 토큰을 PNG 이미지(bytes)로 만든다."""
    img = qrcode.make(token, box_size=10, border=4)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


if "result" not in st.session_state:
    st.session_state.result = None

st.title("🎫 학교축제 방문자 사전등록")
st.caption("축제 방문 전 정보를 등록해 주세요. 등록이 완료되면 입장용 QR코드가 발급됩니다.")

if st.session_state.result is None:
    # ---------- 등록 화면 ----------
    with st.form("register_form"):
        school = st.text_input("학교 *")
        student_id = st.text_input("학번", placeholder="해당 없으면 비워 두세요")
        name = st.text_input("이름 *")
        phone = st.text_input("연락처 *", placeholder="010-1234-5678")
        purpose = st.selectbox("방문 목적 *", PURPOSES)
        agree = st.checkbox("개인정보(이름·연락처) 수집·이용에 동의합니다. 축제 입장 확인에만 사용하며 축제 후 파기합니다.")
        submitted = st.form_submit_button("등록하기", type="primary")

    if submitted:
        if not (school.strip() and name.strip() and phone.strip()):
            st.error("학교, 이름, 연락처는 반드시 입력해 주세요.")
        elif not agree:
            st.error("개인정보 수집·이용에 동의해야 등록할 수 있습니다.")
        else:
            with st.spinner("등록 중입니다..."):
                res = call_api("register", visitor={
                    "school": school, "student_id": student_id,
                    "name": name, "phone": phone, "purpose": purpose,
                })
            if res.get("ok"):
                st.session_state.result = {"name": name.strip(), "token": res["token"], "message": res["message"]}
                st.rerun()
            else:
                st.error(res.get("message", "등록에 실패했습니다."))
else:
    # ---------- QR 발급 화면 ----------
    r = st.session_state.result
    st.success(r["message"])
    st.subheader(f"{r['name']} 님의 입장 QR코드")

    png = make_qr(r["token"])
    st.image(png, width=280)
    st.info("축제 당일 입구에서 이 QR코드를 보여 주세요. 화면을 캡처하거나 아래 버튼으로 저장해 두세요.")
    st.download_button("📥 QR코드 저장", data=png, file_name="festival_qr.png", mime="image/png")

    if st.button("다른 사람 등록하기"):
        st.session_state.result = None
        st.rerun()
