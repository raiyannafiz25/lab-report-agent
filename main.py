import streamlit as st
from openai import OpenAI
from pypdf import PdfReader
import pandas as pd
import matplotlib.pyplot as plt
from docx import Document
import io, base64

st.set_page_config(page_title="Lab Report Agent", page_icon="🧪", layout="wide")
SYSTEM="""You are Lab Report Agent, an engineering laboratory assistant.
Use the supplied laboratory manual as the primary source. Never invent measurements,
observations, apparatus, or results. Calculated values must be labeled. Cite manual
claims as [Page N]. If information is missing, say so. Keep explanations suitable
for undergraduate engineering students."""

def pages_from_pdf(data):
    r=PdfReader(io.BytesIO(data))
    return [(i,p.extract_text() or "") for i,p in enumerate(r.pages,1)]

def context(pages,q=""):
    terms=[x.lower() for x in q.split() if len(x)>2]
    ranked=sorted(pages,key=lambda x:sum(x[1].lower().count(t) for t in terms),reverse=True)
    chosen=[x for x in ranked if any(t in x[1].lower() for t in terms)][:8] or ranked[:6]
    return "\n\n".join(f"[Page {n}]\n{text}" for n,text in chosen)[:30000]

def ask(key,model,prompt,manual,data=""):
    c=OpenAI(api_key=key)
    r=c.responses.create(model=model,instructions=SYSTEM,
        input=f"MANUAL:\n{manual}\n\nDATA:\n{data or 'None'}\n\nREQUEST:\n{prompt}")
    return r.output_text

def photo_read(key,model,img):
    c=OpenAI(api_key=key)
    b64=base64.b64encode(img.getvalue()).decode()
    r=c.responses.create(model=model,input=[{"role":"user","content":[
        {"type":"input_text","text":"Read this laboratory observation table. Return a CSV code block. Preserve visible values exactly. Use [UNCLEAR] instead of guessing. List uncertain cells after the table."},
        {"type":"input_image","image_url":f"data:{img.type};base64,{b64}"}
    ]}])
    return r.output_text

st.title("🧪 Lab Report Agent")
st.caption("Tablet-friendly laboratory assistant")

with st.sidebar:
    st.header("AI settings")
    key=st.text_input("OpenAI API key",type="password")
    model=st.text_input("Model","gpt-5-mini")
    st.info("For personal testing only. Never commit an API key to GitHub.")

if "pages" not in st.session_state: st.session_state.pages=[]
if "df" not in st.session_state: st.session_state.df=None

pdf=st.file_uploader("📄 Upload laboratory manual (PDF)",type="pdf")
if pdf:
    try:
        st.session_state.pages=pages_from_pdf(pdf.getvalue())
        st.success(f"Manual loaded: {len(st.session_state.pages)} pages.")
    except Exception as e: st.error(str(e))

if not st.session_state.pages:
    st.info("Upload a lab manual to start.")
    st.stop()

t1,t2,t3,t4=st.tabs(["💬 Ask Manual","📷 Photo Table","📊 Data & Graph","📝 Report"])

with t1:
    q=st.text_area("Question",placeholder="Explain the principle and cite the manual.")
    if st.button("Ask AI"):
        if not key: st.error("Enter the API key in the sidebar.")
        elif not q.strip(): st.warning("Write a question.")
        else:
            try:
                data=st.session_state.df.to_string(index=False) if st.session_state.df is not None else ""
                st.markdown(ask(key,model,q,context(st.session_state.pages,q),data))
            except Exception as e: st.error(str(e))

with t2:
    img=st.file_uploader("Upload a clear observation-table photo",type=["jpg","jpeg","png"])
    if img and st.button("Extract table"):
        if not key: st.error("Enter the API key first.")
        else:
            try:
                st.markdown(photo_read(key,model,img))
                st.warning("Verify every number before calculations.")
            except Exception as e: st.error(str(e))

with t3:
    csv=st.file_uploader("Upload experimental CSV",type="csv")
    if csv:
        try: st.session_state.df=pd.read_csv(csv)
        except Exception as e: st.error(str(e))
    if st.session_state.df is not None:
        df=st.session_state.df
        st.dataframe(df,use_container_width=True)
        if len(df.columns)>=2:
            x=st.selectbox("X axis",list(df.columns))
            y=st.selectbox("Y axis",list(df.columns),index=1)
            if st.button("Generate graph"):
                fig,ax=plt.subplots()
                ax.plot(df[x],df[y],marker="o")
                ax.set(xlabel=x,ylabel=y)
                ax.grid(True); st.pyplot(fig)
                b=io.BytesIO(); fig.savefig(b,format="png",dpi=180,bbox_inches="tight")
                st.download_button("Download graph",b.getvalue(),"lab_graph.png","image/png")

with t4:
    exp=st.text_input("Experiment name","Engineering Laboratory Experiment")
    if st.button("Generate report"):
        if not key: st.error("Enter the API key first.")
        else:
            data=st.session_state.df.to_string(index=False) if st.session_state.df is not None else ""
            prompt=f"""Generate report-ready content for {exp}. Use exactly:
Objective:
Theory:
Calculations/Results:
Discussion:
Conclusion:
Cite manual pages for theory. Use only supplied data for numerical results. Never invent measurements."""
            try:
                st.session_state.report=ask(key,model,prompt,context(st.session_state.pages,exp),data)
            except Exception as e: st.error(str(e))
    if st.session_state.get("report"):
        edited=st.text_area("Review/edit before export",st.session_state.report,height=450)
        doc=Document(); doc.add_heading(exp,0)
        for block in edited.split("\n\n"): doc.add_paragraph(block)
        path="/tmp/lab_report.docx"; doc.save(path)
        with open(path,"rb") as f:
            st.download_button("📄 Download DOCX",f.read(),"lab_report.docx",
              "application/vnd.openxmlformats-officedocument.wordprocessingml.document")

st.divider()
st.caption("Always verify extracted measurements and calculations before submission.")
