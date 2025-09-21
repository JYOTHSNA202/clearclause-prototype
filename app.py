# app.py
import streamlit as st
from PIL import Image
import pytesseract
from googletrans import Translator
import openai
import re
import json
import numpy as np
import cv2
from io import BytesIO

openai.api_key = "YOUR_OPENAI_KEY"  # or use env variable

RISK_KEYWORDS = ["auto-renewal","indemnify","arbitration","penalty","terminate","waive","non-refundable"]

LANG_MAP = {"en":"English","hi":"Hindi","ta":"Tamil","te":"Telugu","bn":"Bengali"}

def ocr_image(img, lang='eng'):
    img_cv = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(img_cv, cv2.COLOR_BGR2GRAY)
    th = cv2.adaptiveThreshold(gray,255,cv2.ADAPTIVE_THRESH_GAUSSIAN_C,cv2.THRESH_BINARY,11,2)
    return pytesseract.image_to_string(th, lang=lang)

def translate(text, src, dest):
    try:
        return Translator().translate(text, src=src, dest=dest).text
    except:
        return text

def heuristic_risk(text):
    hits = sum(k in text.lower() for k in RISK_KEYWORDS)
    return "High" if hits>=3 else "Medium" if hits>=1 else "Low"

def call_openai(text):
    prompt = f"""You are a legal assistant. Summarize the following clause in simple English, list risks, suggest 2 next steps, and give risk_score (Low/Medium/High). Return valid JSON only.
Clause: \"\"\"{text}\"\"\""""
    resp = openai.ChatCompletion.create(
        model="gpt-3.5-turbo",
        messages=[{"role":"user","content":prompt}],
        temperature=0.0,
        max_tokens=500
    )
    raw = resp['choices'][0]['message']['content']
    try:
        m = re.search(r"\{.*\}", raw, re.S)
        return json.loads(m.group(0))
    except:
        return {"summary":text[:300], "risks":[], "next_steps":[], "risk_score":heuristic_risk(text)}

# --- Streamlit UI ---
st.title("ClearClause Local Prototype")
lang = st.selectbox("Document language", list(LANG_MAP.keys()), format_func=lambda k: LANG_MAP[k])
mode = st.radio("Input mode", ["Paste text", "Upload image"])
raw_text = ""

if mode=="Paste text":
    raw_text = st.text_area("Paste clause here", height=200)
else:
    uploaded = st.file_uploader("Upload screenshot", type=["png","jpg","jpeg"])
    if uploaded:
        img = Image.open(uploaded)
        st.image(img, caption="Uploaded Image")
        tess_lang = {'en':'eng','hi':'hin','ta':'tam','te':'tel','bn':'ben'}.get(lang,'eng')
        raw_text = ocr_image(img, tess_lang)
        st.text_area("Extracted text", value=raw_text, height=200)

auto_trans = st.checkbox("Auto-translate to English", value=True)
if st.button("Simplify"):
    if not raw_text.strip():
        st.error("Provide text or image")
    else:
        english_text = translate(raw_text, src=lang, dest='en') if auto_trans and lang!="en" else raw_text
        parsed = call_openai(english_text)
        back_summary = translate(parsed["summary"], src='en', dest=lang) if lang!="en" else parsed["summary"]

        st.subheader("Summary")
        st.write(parsed["summary"])
        if lang!="en":
            st.subheader(f"Simplified ({LANG_MAP[lang]})")
            st.write(back_summary)
        st.subheader("Risks / Red Flags")
        st.write(parsed.get("risks",[]))
        st.subheader("Next Steps")
        st.write(parsed.get("next_steps",[]))
        st.subheader("Risk Score")
        st.write(parsed.get("risk_score"))
        st.download_button("Download JSON", data=json.dumps(parsed, ensure_ascii=False, indent=2), file_name="result.json")
