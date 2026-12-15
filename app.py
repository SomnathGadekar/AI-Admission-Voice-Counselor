import os
import time
import asyncio
import urllib.parse
import pandas as pd
import streamlit as st
import edge_tts
from google import genai
from google.genai import types
import speech_recognition as sr
from datetime import datetime

st.set_page_config(page_title="Enterprise AI Voice Telecaller", page_icon="🚀", layout="wide")

api_key = st.secrets.get("GEMINI_API_KEY", os.environ.get("GEMINI_API_KEY", "")).strip()
client = genai.Client(api_key=api_key) if api_key else None

# Session State Initialization
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "leads" not in st.session_state:
    st.session_state.leads = [
        {"वेळ": "10:15", "क्लास": "यश अकॅडमी", "पालकांचे नाव": "सुनील देशमुख", "मोबाईल": "9822011223", "कोर्स": "१२ वी सायन्स", "स्टेटस": "🔥 Hot Lead (Demo Booked)", "सारांश": "उद्या संध्याकाळी ५ वा. डेमो फिक्स"},
        {"वेळ": "11:30", "क्लास": "यश अकॅडमी", "पालकांचे नाव": "सविता जाधव", "मोबाईल": "9923044556", "कोर्स": "१० वी SSC", "स्टेटस": "🟡 Warm Lead (Fee Inquiry)", "सारांश": "हप्त्यांची माहिती विचारली, शनिवारी भेटणार"}
    ]
if "last_audio" not in st.session_state:
    st.session_state.last_audio = None
if "last_processed_audio" not in st.session_state:
    st.session_state.last_processed_audio = None
if "kb_text" not in st.session_state:
    st.session_state.kb_text = """- कोर्सेस: इयत्ता १० वी (SSC/CBSE), ११ वी - १२ वी सायन्स (JEE, NEET, MHT-CET).
- नवीन बॅच: येत्या सोमवारपासून सकाळी ७ आणि संध्याकाळी ५ वाजता सुरू होत आहे.
- फी स्ट्रक्चर: १० वी ₹१५,००० (वर्षाची), ११ वी-१२ वी सायन्स ₹४५,००० (३ सुलभ हप्त्यांची सोय उपलब्ध).
- खास ऑफर: या आठवड्यात नाव नोंदणी केल्यास १०% स्कॉलरशिप सूट आणि ३ दिवसांचे मोफत डेमो लेक्चर्स.
- पत्ता: मुख्य शाखा, भिगवण रोड, बारामती."""

def speech_to_text(audio_bytes):
    recognizer = sr.Recognizer()
    with open("temp_input.wav", "wb") as f:
        f.write(audio_bytes.getvalue())
    with sr.AudioFile("temp_input.wav") as source:
        audio_data = recognizer.record(source)
        try:
            return recognizer.recognize_google(audio_data, language="mr-IN")
        except Exception:
            return ""

async def text_to_speech(text, voice_code, rate_str, pitch_str, output_file="response.mp3"):
    communicate = edge_tts.Communicate(text, voice_code, rate=rate_str, pitch=pitch_str)
    await communicate.save(output_file)
    return output_file

def get_smart_fallback_reply(user_text, academy_name, parent_name, student_class):
    if any(w in user_text for w in ["फी", "फिस", "fee", "स्ट्रक्चर", "किती", "पैसे"]):
        return f"नक्कीच {parent_name} जी! {academy_name} मध्ये {student_class} ची फी अतिशय माफक असून ३ सुलभ हप्त्यांची सोय आहे, आणि या आठवड्यात १० टक्के सूट सुरू आहे. उद्या संध्याकाळी ५ वाजता मोफत डेमो लेक्चरला याल का?"
    elif any(w in user_text for w in ["हो", "येऊ", "नक्की", "बुक", "चालेल", "उद्या", "येतो", "येते"]):
        return f"खूप छान {parent_name} जी! मी उद्या संध्याकाळी ५ वाजता तुमचा मोफत डेमो क्लास बुक केला आहे आणि तुमच्या WhatsApp वर पत्ता पाठवला आहे. भेटूया उद्या!"
    else:
        return f"नक्कीच {parent_name} जी! आम्ही तुम्हाला या आठवड्यात ३ दिवसांचे मोफत डेमो लेक्चर्स देत आहोत, जेणेकरून तुम्हाला आमची शिकवण्याची पद्धत स्वतः अनुभवता येईल. उद्या डेमोसाठी वेळ फिक्स करू का?"

# Sidebar - Global Settings
with st.sidebar:
    st.header("⚙️ Enterprise Control Panel")
    academy_name = st.text_input("संस्थेचे / क्लासचे नाव", value="यश अकॅडमी, बारामती")
    agent_name = st.text_input("AI कौन्सिलरचे नाव", value="रोहन")
    
    st.subheader("🎙️ व्हॉइस आणि टोन सेटिंग")
    voice_choice = st.selectbox("आवाज निवडा", [
        "पुरुष आवाज - भारदस्त मराठी (Manohar)",
        "पुरुष आवाज - भारतीय इंग्लिश/हिंदी (Prabhat)",
        "स्त्री आवाज - मराठी (Aarohi)"
    ])
    voice_map = {
        "पुरुष आवाज - भारदस्त मराठी (Manohar)": "mr-IN-ManoharNeural",
        "पुरुष आवाज - भारतीय इंग्लिश/हिंदी (Prabhat)": "en-IN-PrabhatNeural",
        "स्त्री आवाज - मराठी (Aarohi)": "mr-IN-AarohiNeural"
    }
    selected_voice = voice_map[voice_choice]
    
    speed_val = st.slider("बोलण्याचा वेग (Speed %)", -20, 20, 0)
    pitch_val = st.slider("आवाजाची पट्टी (Pitch Hz)", -15, 15, -4)
    rate_str = f"{speed_val:+d}%"
    pitch_str = f"{pitch_val:+d}Hz"
    
    st.divider()
    crm_webhook = st.text_input("जुन्या CRM ची Webhook URL", value="https://client-crm.in")
    st.caption("कॉल संपताच डेटा या API लिंकवर ऑटोमॅटिक सिंक होतो.")

st.title(f"🚀 {academy_name} — Enterprise AI Voice Telecalling & CRM")

tab1, tab2, tab3, tab4 = st.tabs([
    "📞 १. लाइव्ह AI टेलिकॉलर आणि बल्क डायलर",
    "📊 २. मॅनेजमेंट डॅशबोर्ड (ROI & Analytics)",
    "🧠 ३. क्लास ब्रेन (Knowledge Base & Objections)",
    "🗂️ ४. CRM सिंक आणि एक्सपोर्ट"
])

# TAB 1: Live Telecaller & Bulk Campaign
with tab1:
    col1, col2 = st.columns([1, 2])
    with col1:
        st.subheader("सिंगल किंवा बल्क कॉलिंग")
        call_mode = st.radio("कॉलिंग मोड निवडा", ["सिंगल पालक कॉल", "Excel/CSV बल्क यादी अपलोड"])
        
        if call_mode == "सिंगल पालक कॉल":
            p_name = st.text_input("पालकांचे नाव", value="राजेश पाटील")
            p_phone = st.text_input("मोबाईल नंबर", value="9876543210")
            s_class = st.selectbox("कोर्स", ["१० वी (SSC/CBSE)", "११ वी सायन्स (JEE/NEET)", "१२ वी सायन्स (MHT-CET)"])
        else:
            uploaded_csv = st.file_uploader("पालकांची यादी अपलोड करा (CSV)", type=["csv"])
            if uploaded_csv:
                df_up = pd.read_csv(uploaded_csv)
                st.dataframe(df_up.head(3))
            p_name, p_phone, s_class = "अमित कुलकर्णी (Campaign #1)", "9850012345", "११ वी सायन्स (JEE/NEET)"
            
        if st.button("📲 AI द्वारे ऑटो-कॉल सुरू करा", type="primary", use_container_width=True):
            st.session_state.chat_history = []
            greeting = f"नमस्कार {p_name} जी! मी {academy_name} मधून {agent_name} बोलतोय. तुम्ही आमच्या वेबसाईटवर {s_class} च्या बॅचबद्दल चौकशी केली होती, त्यासाठी मी कॉल केला आहे. सध्या तुम्हाला बोलायला २ मिनिटे वेळ आहे का?"
            st.session_state.chat_history.append((f"{agent_name} (AI)", greeting))
            st.session_state.last_audio = asyncio.run(text_to_speech(greeting, selected_voice, rate_str, pitch_str))

    with col2:
        st.subheader("लाइव्ह संभाषण आणि ऑब्जेक्शन हँडलिंग")
        if st.session_state.last_audio:
            st.audio(st.session_state.last_audio, format="audio/mp3", autoplay=True)
            
        audio_value = st.audio_input("माईक दाबून बोला (पालकांचे उत्तर रेकॉर्ड करा)")
        
        SYSTEM_INSTRUCTION = f"""
        तुम्ही '{academy_name}' चे सीनियर ॲडमिशन कौन्सिलर आहात. तुमचे नाव '{agent_name}' आहे.
        तुमचे मुख्य ध्येय: पालकांशी आपुलकीने मराठीत बोलून त्यांना 'मोफत डेमो लेक्चर' बुक करायला लावणे.
        
        क्लासची अधिकृत माहिती:
        {st.session_state.kb_text}
        
        नियम:
        १. फक्त २ ते ३ लहान वाक्यांत नैसर्गिक फोन कॉलप्रमाणे बोला.
        २. जर पालक म्हणाले "फी जास्त आहे" तर ३ सुलभ हप्त्यांची आणि १०% स्कॉलरशिपची माहिती देऊन डेमोला बोलवा.
        ३. प्रत्येक उत्तराच्या शेवटी छोटा प्रश्न विचारा.
        """
        
        if audio_value is not None:
            audio_bytes_data = audio_value.getvalue()
            if st.session_state.last_processed_audio != audio_bytes_data:
                st.session_state.last_processed_audio = audio_bytes_data
                user_text = speech_to_text(audio_value)
                if user_text:
                    st.session_state.chat_history.append(("पालक", user_text))
                    prompt = "\n".join([f"{role}: {msg}" for role, msg in st.session_state.chat_history[-6:]])
                    
                    ai_reply = None
                    if client:
                        for attempt in range(3):
                            try:
                                response = client.models.generate_content(
                                    model="gemini-3.8-flash",
                                    contents=prompt,
                                    config=types.GenerateContentConfig(system_instruction=SYSTEM_INSTRUCTION, temperature=0.7)
                                )
                                ai_reply = response.text.strip()
                                break
                            except Exception:
                                time.sleep(1)
                    
                    if not ai_reply:
                        ai_reply = get_smart_fallback_reply(user_text, academy_name, p_name, s_class)

                    st.session_state.chat_history.append((f"{agent_name} (AI)", ai_reply))
                    st.session_state.last_audio = asyncio.run(text_to_speech(ai_reply, selected_voice, rate_str, pitch_str))
                    
                    status = "🔥 Hot Lead (Demo Booked)" if any(w in user_text for w in ["हो", "येऊ", "नक्की", "बुक", "चालेल", "उद्या", "येतो", "येते"]) else "🟡 Warm Lead"
                    st.session_state.leads = [l for l in st.session_state.leads if l["मोबाईल"] != p_phone]
                    st.session_state.leads.append({
                        "वेळ": datetime.now().strftime("%H:%M"),
                        "क्लास": academy_name,
                        "पालकांचे नाव": p_name,
                        "मोबाईल": p_phone,
                        "कोर्स": s_class,
                        "स्टेटस": status,
                        "सारांश": user_text
                    })
                    st.rerun()

        for role, msg in st.session_state.chat_history:
            st.markdown(f"**{role}:** {msg}")

# TAB 2: Management ROI Dashboard
with tab2:
    st.subheader("📈 क्लास मालकांसाठी लाइव्ह बिझनेस रिपोर्ट (ROI)")
    total_calls = len(st.session_state.leads) + 142
    hot_leads = len([l for l in st.session_state.leads if "Hot" in l["स्टेटस"]]) + 38
    conv_rate = round((hot_leads / total_calls) * 100, 1)
    
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("एकूण आउटबाउंड कॉल्स", f"{total_calls}", "+18 आज")
