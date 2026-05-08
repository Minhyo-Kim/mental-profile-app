import streamlit as st
import pandas as pd
import sys, os, re, zipfile
sys.path.insert(0, os.path.dirname(__file__))
from generate_ppt import load_athlete_data, generate_ppt_bytes, generate_ai_commentary
from datetime import datetime
from io import BytesIO

st.set_page_config(page_title="멘탈 프로파일 생성기", page_icon="🧠", layout="centered")
st.markdown("""
<style>
.stButton>button{width:100%;background:#1a1a2e;color:white;border:none;padding:.6rem 1rem;border-radius:8px;font-size:15px;font-weight:500}
.stButton>button:hover{background:#16213e}
.stDownloadButton>button{width:100%;background:#0f7a5a;color:white;border:none;padding:.7rem 1rem;border-radius:8px;font-size:15px;font-weight:600}
</style>
""", unsafe_allow_html=True)

st.title("🧠 멘탈 프로파일 PPT 생성기")
st.caption("엑셀 데이터 → 선수별 심리측정 결과 PPT 자동 생성")

# ── 사이드바: 설정 ──
with st.sidebar:
    st.header("⚙️ 설정")
    api_key = st.text_input("Claude API 키", type="password",
        help="총평 AI 자동 생성에 필요합니다. https://console.anthropic.com 에서 발급")
    use_ai = st.toggle("AI 총평 자동 생성", value=True,
        help="켜면 Claude AI가 선수 점수에 맞는 총평을 자동으로 작성합니다")
    if use_ai and not api_key:
        st.warning("API 키를 입력해야 AI 총평이 생성됩니다")
    st.divider()
    st.caption("총평 없이도 PPT 생성 가능합니다")

st.divider()

col1, col2 = st.columns(2)
with col1:
    excel_file = st.file_uploader("📊 엑셀 파일", type=["xlsx","xls"])
with col2:
    ppt_file = st.file_uploader("📑 PPT 템플릿", type=["pptx"])

if excel_file and ppt_file:
    try:
        df = pd.read_excel(excel_file, sheet_name='개인측정코딩')
        athletes = df['성명'].dropna().tolist()
    except Exception as e:
        st.error(f"엑셀 오류: {e}"); st.stop()

    st.divider()
    mode = st.radio("생성 방식", ["선수 한 명", "전체 선수 일괄 생성"], horizontal=True)
    ppt_bytes = ppt_file.read()

    def run_generate(name, show_preview=True):
        data = load_athlete_data(df, name)
        # AI 총평 생성
        if use_ai and api_key:
            with st.spinner(f"✍️ {name} 선수 총평 AI 작성 중..."):
                try:
                    os.environ['ANTHROPIC_API_KEY'] = api_key
                    commentary = generate_ai_commentary(data)
                    data['commentary'] = commentary
                    if show_preview:
                        with st.expander("📝 생성된 총평 미리보기"):
                            st.write(commentary)
                except Exception as e:
                    st.warning(f"총평 생성 실패 (API 오류): {e}\n총평 없이 PPT를 생성합니다.")
        result = generate_ppt_bytes(ppt_bytes, data)
        today = datetime.today().strftime("%Y%m%d")
        sport_safe = re.sub(r'[,/ ]','_', data['sport']).strip('_')
        fname = f"{today}_{sport_safe}_{name}_멘탈프로파일.pptx"
        return result, fname, data

    if mode == "선수 한 명":
        selected = st.selectbox("선수 선택", athletes)
        if st.button("PPT 생성하기 →"):
            with st.spinner(f"📊 {selected} 선수 데이터 처리 중..."):
                try:
                    result, fname, data = run_generate(selected)
                    st.success(f"✅ {selected} 선수 PPT 완성!")
                    with st.expander("📋 점수 요약"):
                        c1,c2,c3 = st.columns(3)
                        c1.metric("낙관성", f"{data['optimism']}/30")
                        c2.metric("특성불안", f"{data['trait_anxiety']}/30")
                        c3.metric("상태자신감", f"{data['state_confidence']}/30")
                        c1.metric("인지불안", f"{data['cognitive_anxiety']}/30")
                        c2.metric("신체불안", f"{data['somatic_anxiety']}/30")
                        c3.metric("능력입증", f"{round(data['sc_ability'],1)}/5")
                    st.download_button("⬇️ 다운로드", data=result, file_name=fname,
                        mime="application/vnd.openxmlformats-officedocument.presentationml.presentation")
                except Exception as e:
                    st.error(f"오류: {e}")

    else:
        st.info(f"총 {len(athletes)}명 PPT를 생성합니다.")
        if use_ai and api_key:
            st.info("AI 총평 포함 — 선수 1명당 약 10~15초 소요됩니다.")
        if st.button(f"전체 {len(athletes)}명 일괄 생성 →"):
            zip_buf = BytesIO(); errors = []
            progress = st.progress(0, text="생성 중...")
            status = st.empty()
            with zipfile.ZipFile(zip_buf, 'w') as zf:
                for i, name in enumerate(athletes):
                    status.write(f"⏳ {name} 처리 중... ({i+1}/{len(athletes)})")
                    try:
                        result, fname, _ = run_generate(name, show_preview=False)
                        zf.writestr(fname, result)
                    except Exception as e:
                        errors.append(f"{name}: {e}")
                    progress.progress((i+1)/len(athletes))
            status.empty()
            zip_buf.seek(0)
            st.success(f"✅ {len(athletes)-len(errors)}명 완성!" +
                       (f" ({len(errors)}명 오류)" if errors else ""))
            if errors:
                with st.expander("오류 목록"):
                    [st.write(e) for e in errors]
            st.download_button("⬇️ 전체 ZIP 다운로드", data=zip_buf.read(),
                file_name=f"멘탈프로파일_전체_{datetime.today().strftime('%Y%m%d')}.zip",
                mime="application/zip")

else:
    st.info("👆 엑셀 파일과 PPT 템플릿을 업로드해주세요.")
    with st.expander("사용 방법"):
        st.markdown("""
        1. 왼쪽 사이드바에 **Claude API 키** 입력 (AI 총평 자동 생성용)
        2. **엑셀 파일** 업로드 (`개인측정코딩` 시트 포함)
        3. **PPT 템플릿** 업로드
        4. 선수 선택 후 **PPT 생성** 클릭
        5. 완성 파일 **다운로드**

        > **API 키 없이도** 총평 제외한 PPT는 생성 가능합니다.
        > API 키는 https://console.anthropic.com 에서 무료로 발급받을 수 있어요.
        """)
