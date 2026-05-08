import streamlit as st
import pandas as pd
import tempfile, os, shutil, re, zipfile
from datetime import datetime
from io import BytesIO

# ── PPT 생성 핵심 로직 ────────────────────────────────────────────────────────

FIXED_RPR = '<a:rPr lang="ko-KR" altLang="ko-KR" sz="1200" dirty="0"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill><a:latin typeface="한컴산뜻돋움" panose="02000000000000000000" pitchFamily="2" charset="-127"/><a:ea typeface="한컴산뜻돋움" panose="02000000000000000000" pitchFamily="2" charset="-127"/></a:rPr>'
FIXED_PPR = '<a:pPr algn="just"><a:lnSpc><a:spcPct val="150000"/></a:lnSpc></a:pPr>'

def replace_nth(text, pattern, replacement, n):
    matches = list(re.finditer(pattern, text))
    if len(matches) < n: return text
    m = matches[n-1]
    return text[:m.start()] + replacement + text[m.end():]

def xesc(t):
    return t.replace('&','&amp;').replace('<','&lt;').replace('>','&gt;').replace('"','&quot;')

def make_para(text):
    return f'<a:p>{FIXED_PPR}<a:r>{FIXED_RPR}<a:t xml:space="preserve">{xesc(text)}</a:t></a:r></a:p>'

def load_athlete_data(df, athlete_name):
    row = df[df['성명'] == athlete_name]
    if row.empty:
        raise ValueError(f"'{athlete_name}'을 찾을 수 없습니다.")
    row = row.iloc[0]
    dob = str(int(row['생년월일(예: 070801)'])).zfill(6)
    y, m, d = int(dob[:2]), int(dob[2:4]), int(dob[4:6])
    yr = 2000+y if y<=30 else 1900+y
    today = datetime.today()
    return {
        'name': athlete_name,
        'sport': str(row['종목']).strip(),
        'dob_year': yr, 'dob_month': m, 'dob_day': d,
        'measure_year': today.year, 'measure_month': today.month, 'measure_day': today.day,
        'cognitive_anxiety': round(float(row['환_인지불안'])),
        'somatic_anxiety':   round(float(row['환_신체불안'])),
        'state_confidence':  round(float(row['환_자신감'])),
        'trait_anxiety':     int(row['스포츠경쟁불안(합)']),
        'optimism':          int(row['낙관성(합)']),
        'sc_ability':  round(float(row['능력입증(평)']),1),
        'sc_social':   round(float(row['사회적지지(평)']),1),
        'sc_coach':    round(float(row['코치지도력(평)']),1),
        'sc_physical': round(float(row['신체적/정신적 준비(평)']),1),
        'ps_self_talk': round(float(row['혼잣말(평)']),1),
        'ps_auto':      round(float(row['자동적수행(평)']),1),
        'ps_imagery':   round(float(row['심상(평)']),1),
        'ps_relax':     round(float(row['긴장풀기(평)']),1),
        'ps_goal':      round(float(row['목표설정(평)']),1),
        'ps_emotion':   round(float(row['감정조절(평)']),1),
        'ps_negative':  round(float(row['부정적생각(평)']),1),
        'ps_distract':  round(float(row['주의산만(평)']),1),
    }

def generate_commentary(data):
    name = data['name']
    ta, ca, sa, sc = data['trait_anxiety'], data['cognitive_anxiety'], data['somatic_anxiety'], data['state_confidence']
    if ta>=22: td="매우 높은"
    elif ta>=18: td="높은"
    elif ta>=14: td="보통"
    else: td="낮은"
    ca_d = "높게" if ca>=20 else ("중간 수준으로" if ca>=14 else "낮게")
    sa_d = "높게" if sa>=20 else ("중간 수준으로" if sa>=14 else "낮게")
    if ca>=20 or sa>=20:
        anx = f"경쟁상태불안에서는 인지적 불안이 {ca_d}, 신체적 불안이 {sa_d} 나타나 경기 전후로 생각이 많아지거나 몸의 긴장이 올라오는 형태가 나타날 수 있습니다. "
    else:
        anx = f"경쟁상태불안에서는 인지적 불안이 {ca_d}, 신체적 불안이 {sa_d} 나타나 상태불안이 비교적 잘 관리되고 있습니다. "
    if sc<=16: conf = "상태 자신감이 낮게 나타나, 긴장 상황에서 할 수 있다는 마음을 유지하는 것이 쉽지 않을 수 있습니다. "
    elif sc>=23: conf = "상태 자신감이 높게 나타나 경기 상황에서 자기 확신이 강점으로 작용할 수 있습니다. "
    else: conf = "상태 자신감은 보통 수준으로 나타났습니다. "
    p1 = f"{name} 선수의 스포츠심리측정 결과, 스포츠경쟁불안(특성불안)이 {td} 편으로 나타나 중요한 경기일수록 압박감이 크게 작용할 수 있습니다. {anx}{conf}"
    sc_s = {'능력입증':data['sc_ability'],'사회적지지':data['sc_social'],'코치지도력':data['sc_coach'],'신체정신적 준비':data['sc_physical']}
    sc_sorted = sorted(sc_s.items(), key=lambda x:x[1], reverse=True)
    strengths=[k for k,v in sc_sorted if v>=4.0]; weaknesses=[k for k,v in sc_sorted if v<3.5]
    if strengths and weaknesses:
        p2 = f"스포츠 자신감(자신감의 원천)에서는 {', '.join(strengths)}이(가) 높게 나타난 반면, {', '.join(weaknesses)}이(가) 다소 낮게 나타나 이 부분이 자신감으로 충분히 연결되지 못하고 있을 수 있습니다. "
    else:
        p2 = f"스포츠 자신감(자신감의 원천)에서는 {sc_sorted[0][0]}이(가) 가장 높게, {sc_sorted[-1][0]}이(가) 상대적으로 낮게 나타났습니다. "
    pos=[('심상',data['ps_imagery']),('목표설정',data['ps_goal']),('자동적수행',data['ps_auto']),
         ('긴장풀기',data['ps_relax']),('혼잣말',data['ps_self_talk']),('감정조절',data['ps_emotion'])]
    neg=[('부정적 생각',data['ps_negative']),('주의산만',data['ps_distract'])]
    good=[k for k,v in pos if v>=4.0]; weak=[k for k,v in pos if v<3.5]; neg_h=[k for k,v in neg if v>2.0]
    p3 = f"수행전략에서는 {', '.join(good[:3]) if good else '전반적인 전략'}이(가) 비교적 잘 활용되고 있습니다. "
    if weak: p3 += f"{', '.join(weak)}이(가) 이상적인 수준에 못 미치고 있으며, "
    if neg_h: p3 += f"특히 {', '.join(neg_h)}이(가) 높게 나타나 경기 중 수행에 영향을 줄 수 있습니다. 스포츠심리상담을 통해 이를 다루는 방법과 개인에게 맞는 심리기술을 체계적으로 익혀나가길 권장합니다."
    else: p3 += "지속적인 심리기술 훈련을 통해 현재의 강점을 더욱 공고히 하는 것을 권장합니다."
    return p1, p2, p3

def unpack_pptx(pptx_bytes, work_dir):
    os.makedirs(work_dir, exist_ok=True)
    with zipfile.ZipFile(BytesIO(pptx_bytes)) as z:
        z.extractall(work_dir)

def pack_pptx(work_dir):
    buf = BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        for root, dirs, files in os.walk(work_dir):
            for file in files:
                filepath = os.path.join(root, file)
                arcname = os.path.relpath(filepath, work_dir)
                z.write(filepath, arcname)
    buf.seek(0)
    return buf.read()

def update_slide1(path, data):
    with open(path,'r',encoding='utf-8') as f: c=f.read()
    n=data['name']; sp=f"{n[0]} {n[1]} {n[2]}" if len(n)==3 else n
    c=c.replace('>김 도 담<',f'>{sp}<')
    c=c.replace('>레슬링<',f'>{data["sport"]}<')
    dy,dm,dd=data['dob_year'],data['dob_month'],data['dob_day']
    my,mm,md=data['measure_year'],data['measure_month'],data['measure_day']
    i1=c.find('>2009<'); e1=c.find('>일<',i1)+5
    b1=c[i1:e1]
    b1=b1.replace('>2009<',f'>{dy}<',1)
    b1=replace_nth(b1,r'> \d\d<',f'> {dm:02d}<',1)
    b1=replace_nth(b1,r'> \d\d<',f'> {dd:02d}<',2)
    c=c[:i1]+b1+c[e1:]
    i2=c.find('>2026<'); e2=c.find('>일<',i2)+5
    b2=c[i2:e2]
    b2=b2.replace('>2026<',f'>{my}<',1)
    b2=replace_nth(b2,r'> \d\d<',f'> {mm:02d}<',1)
    b2=replace_nth(b2,r'> \d\d<',f'> {md:02d}<',2)
    c=c[:i2]+b2+c[e2:]
    with open(path,'w',encoding='utf-8') as f: f.write(c)

def update_slide2(path, data):
    with open(path,'r',encoding='utf-8') as f: c=f.read()
    for old,new in [('>24<',f'>{data["cognitive_anxiety"]}<'),('>20<',f'>{data["somatic_anxiety"]}<'),
                    ('>16<',f'>{data["state_confidence"]}<'),('>17<',f'>{data["trait_anxiety"]}<'),
                    ('>25<',f'>{data["optimism"]}<'),('>17<',f'>{data["trait_anxiety"]}<'),('>25<',f'>{data["optimism"]}<')]:
        c=c.replace(old,new,1)
    with open(path,'w',encoding='utf-8') as f: f.write(c)

def replace_para(c, anchor, new_text):
    idx=c.find(anchor)
    if idx==-1: return c
    ps=c.rfind('<a:p>',0,idx); pe=c.find('</a:p>',idx)+len('</a:p>')
    return c[:ps]+make_para(new_text)+c[pe:]

def update_slide3(path, data):
    with open(path,'r',encoding='utf-8') as f: c=f.read()
    c=c.replace('>김도담<',f'>{data["name"]}<')
    p1,p2,p3=generate_commentary(data)
    old_sfx=(" 선수의 스포츠심리측정 결과, 전반적으로 시합 상황에서 긴장과 부담을 크게 느끼는 편으로 나타났습니다. "
             "스포츠경쟁불안(특성불안)이 높은 편이라 중요한 경기일수록 압박감이 커지거나 경기 전부터 부담을 많이 느낄 수 있습니다. "
             "상태불안 결과에서는 인지적 불안과 신체적 불안 모두 높게 나타나, 경기 전후로 생각이 많아지고 걱정이 커지는 동시에 "
             "몸의 긴장도 함께 올라오는 형태로 불안이 강하게 나타날 수 있습니다. 특히 상태 자신감이 낮게 나타나, 긴장 상황에서 "
             "&quot;할 수 있다&quot;는 마음을 유지하는 것이 쉽지 않을 수 있습니다. ")
    name=data['name']
    new_sfx=xesc(p1[len(name+' 선수의 '):])
    c=c.replace(old_sfx,f' 선수의 {new_sfx}')
    c=replace_para(c,"스포츠 자신감(자신감의 원천)에서는 ",p2)
    c=replace_para(c,"수행전략에서는 심상과 목표설정이 비교적 잘 활용되고 있으나",p3)
    with open(path,'w',encoding='utf-8') as f: f.write(c)

def generate_ppt_bytes(pptx_bytes, data):
    work_dir = tempfile.mkdtemp()
    try:
        unpack_pptx(pptx_bytes, work_dir)
        slides = os.path.join(work_dir, "ppt", "slides")
        update_slide1(os.path.join(slides,"slide1.xml"), data)
        update_slide2(os.path.join(slides,"slide2.xml"), data)
        update_slide3(os.path.join(slides,"slide3.xml"), data)
        return pack_pptx(work_dir)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

# ── Streamlit UI ──────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="멘탈 프로파일 생성기",
    page_icon="🧠",
    layout="centered"
)

st.markdown("""
<style>
    .main { max-width: 700px; }
    .stButton > button {
        width: 100%;
        background: #1a1a2e;
        color: white;
        border: none;
        padding: 0.6rem 1rem;
        border-radius: 8px;
        font-size: 15px;
        font-weight: 500;
    }
    .stButton > button:hover { background: #16213e; }
    .stDownloadButton > button {
        width: 100%;
        background: #0f7a5a;
        color: white;
        border: none;
        padding: 0.7rem 1rem;
        border-radius: 8px;
        font-size: 15px;
        font-weight: 600;
    }
    .score-box {
        background: #f8f9fa;
        border-radius: 10px;
        padding: 12px 16px;
        margin: 4px 0;
        font-size: 14px;
    }
</style>
""", unsafe_allow_html=True)

st.title("🧠 멘탈 프로파일 PPT 생성기")
st.caption("엑셀 데이터 → 선수별 심리측정 결과 PPT 자동 생성")

st.divider()

# 파일 업로드
col1, col2 = st.columns(2)
with col1:
    excel_file = st.file_uploader("📊 엑셀 파일", type=["xlsx","xls"], help="개인측정코딩 시트가 있는 엑셀")
with col2:
    ppt_file = st.file_uploader("📑 PPT 템플릿", type=["pptx"], help="기존 PPT 템플릿 파일")

if excel_file and ppt_file:
    # 엑셀 파싱
    try:
        df = pd.read_excel(excel_file, sheet_name='개인측정코딩')
        athletes = df['성명'].dropna().tolist()
    except Exception as e:
        st.error(f"엑셀 파일 오류: {e}")
        st.stop()

    st.divider()

    # 선수 선택
    if '전체 (일괄 생성)' :
        mode = st.radio("생성 방식", ["선수 한 명", "전체 선수 일괄 생성"], horizontal=True)
    
    if mode == "선수 한 명":
        selected = st.selectbox("선수 선택", athletes)
        
        if st.button("PPT 생성하기 →"):
            with st.spinner(f"{selected} 선수 PPT 생성 중..."):
                try:
                    ppt_bytes = ppt_file.read()
                    data = load_athlete_data(df, selected)
                    result_bytes = generate_ppt_bytes(ppt_bytes, data)
                    
                    today = datetime.today().strftime("%Y%m%d")
                    sport_safe = re.sub(r'[,/ ]','_', data['sport']).strip('_')
                    filename = f"{today}_{sport_safe}_{selected}_멘탈프로파일.pptx"
                    
                    # 점수 미리보기
                    st.success(f"✅ {selected} 선수 PPT 완성!")
                    with st.expander("📋 점수 확인"):
                        c1,c2,c3 = st.columns(3)
                        c1.metric("낙관성", f"{data['optimism']}/30")
                        c2.metric("특성불안", f"{data['trait_anxiety']}/30")
                        c3.metric("상태자신감", f"{data['state_confidence']}/30")
                        c1.metric("인지불안", f"{data['cognitive_anxiety']}/30")
                        c2.metric("신체불안", f"{data['somatic_anxiety']}/30")
                    
                    st.download_button(
                        label=f"⬇️  {filename} 다운로드",
                        data=result_bytes,
                        file_name=filename,
                        mime="application/vnd.openxmlformats-officedocument.presentationml.presentation"
                    )
                except Exception as e:
                    st.error(f"오류 발생: {e}")

    else:  # 전체 일괄 생성
        st.info(f"총 {len(athletes)}명의 PPT를 생성합니다.")
        
        if st.button(f"전체 {len(athletes)}명 PPT 일괄 생성 →"):
            ppt_bytes = ppt_file.read()
            zip_buf = BytesIO()
            errors = []
            
            progress = st.progress(0, text="생성 중...")
            with zipfile.ZipFile(zip_buf, 'w') as zf:
                for i, name in enumerate(athletes):
                    try:
                        data = load_athlete_data(df, name)
                        result = generate_ppt_bytes(ppt_bytes, data)
                        today = datetime.today().strftime("%Y%m%d")
                        sport_safe = re.sub(r'[,/ ]','_', data['sport']).strip('_')
                        fname = f"{today}_{sport_safe}_{name}_멘탈프로파일.pptx"
                        zf.writestr(fname, result)
                    except Exception as e:
                        errors.append(f"{name}: {e}")
                    progress.progress((i+1)/len(athletes), text=f"{name} 완료 ({i+1}/{len(athletes)})")
            
            zip_buf.seek(0)
            st.success(f"✅ {len(athletes) - len(errors)}명 완성!" + (f" ({len(errors)}명 오류)" if errors else ""))
            if errors:
                with st.expander("오류 목록"):
                    for e in errors: st.write(e)
            
            st.download_button(
                label="⬇️  전체 ZIP 다운로드",
                data=zip_buf.read(),
                file_name=f"멘탈프로파일_전체_{datetime.today().strftime('%Y%m%d')}.zip",
                mime="application/zip"
            )

else:
    st.info("👆 위에서 엑셀 파일과 PPT 템플릿을 업로드해주세요.")
    with st.expander("사용 방법"):
        st.markdown("""
        1. **엑셀 파일** 업로드 — `개인측정코딩` 시트가 있는 파일
        2. **PPT 템플릿** 업로드 — 기존에 쓰던 PPT 파일  
        3. 선수 선택 후 **PPT 생성** 클릭
        4. 완성된 파일 **다운로드**
        
        > 전체 선수를 한 번에 만들 때는 **일괄 생성** 선택
        """)
