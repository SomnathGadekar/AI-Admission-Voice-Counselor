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

st.set_page_config(page_title="AI Admission Counselor", page_icon="📞", layout="wide")

api_key = st.secrets.get("GEMINI_API_KEY", os.environ.get("GEMINI_API_KEY", "")).strip()
client = genai.Client(api_key=api_key) if api_key else None

if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "leads" not in st.session_state:
    st.session_state.leads = []
if "last_audio" not in st.session_state:
    st.session_state.last_audio = None
if "last_processed_audio" not in st.session_state:
    st.session_state.last_processed_audio = None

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

async def text_to_speech(text, output_file="response.mp3"):
    communicate = edge_tts.Communicate(text, "mr-IN-AarohiNeural", rate="+10%")
    await communicate.save(output_file)
    return output_file

def get_smart_fallback_reply(user_text, academy_name, parent_name, student_class):
    """जर सर्व्हरवर तात्पुरती गर्दी असेल तर डेमो अडू नये म्हणून स्मार्ट बॅकअप उत्तर"""
    if any(w in user_text for w in ["फी", "फिस", "fee", "स्ट्रक्चर", "किती", "पैसे"]):
        return f"नक्कीच {parent_name} जी! {academy_name} मध्ये {student_class} ची वर्षाची फी अतिशय माफक असून हप्त्यांचीही सोय आहे, आणि या आठवड्यात १० टक्के सूट सुरू आहे. उद्या संध्याकाळी ५ वाजता मोफत डेमो लेक्चरला याल का?"
    elif any(w in user_text for w in ["हो", "येऊ", "नक्की", "बुक", "चालेल", "उद्या", "येतो", "येते"]):
        return f"खूप छान {parent_name} जी! मी उद्या संध्याकाळी ५ वाजता तुमचा मोफत डेमो क्लास बुक केला आहे आणि तुमच्या WhatsApp वर पत्ता पाठवला आहे. भेटूया उद्या!"
    elif any(w in user_text for w in ["वेळ", "बॅच", "कधी", "सुरू"]):
        return f"आपली नवीन बॅच येत्या सोमवारपासून सकाळी आणि संध्याकाळी अशा दोन्ही वेळेत सुरू होत आहे. तुम्हाला कोणती वेळ जास्त सोयीची वाटते?"
    else:
        return f"नक्कीच {parent_name} जी! आम्ही तुम्हाला या आठवड्यात ३ दिवसांचे मोफत डेमो लेक्चर्स देत आहोत, जेणेकरून तुम्हाला आमची शिकवण्याची पद्धत स्वतः अनुभवता येईल. उद्या डेमोसाठी वेळ फिक्स करू का?"

st.title("📞 AI Admission Telecaller & CRM Agent (Live Demo)")
st.markdown("**वैशिष्ट्य:** हा एजंट स्वतःहून पालकांना कॉल करतो, मराठीत बोलून **मोफत डेमो लेक्चर बुक करतो** आणि थेट तुमच्या **CRM मध्ये डेटा सेव्ह** करतो.")

col1, col2 = st.columns([1, 2])

with col1:
    st.subheader("१. क्लास आणि कॉल सेटअप")
    academy_name = st.text_input("कोचिंग क्लासचे नाव (डेमोसाठी)", value="यश अकॅडमी, बारामती")
    p_name = st.text_input("पालकांचे नाव", value="राजेश पाटील")
    p_phone = st.text_input("मोबाईल नंबर (१० अंकी)", value="9876543210")
    s_class = st.selectbox("कोर्स", ["१० वी (SSC/CBSE)", "११ वी सायन्स (JEE/NEET)", "१२ वी सायन्स (MHT-CET)"])
    
    if st.button("📲 AI द्वारे पालकांना कॉल लावा", type="primary", use_container_width=True):
        st.session_state.chat_history = []
        greeting = f"नमस्कार {p_name} जी! मी {academy_name} मधून आरती बोलतेय. तुम्ही आमच्या वेबसाईटवर {s_class} च्या बॅचबद्दल चौकशी केली होती, त्यासाठी मी कॉल केला आहे. सध्या तुम्हाला बोलायला २ मिनिटे वेळ आहे का?"
        st.session_state.chat_history.append(("आरती (AI)", greeting))
        st.session_state.last_audio = asyncio.run(text_to_speech(greeting))

SYSTEM_INSTRUCTION = f"""
तुम्ही '{academy_name}' चे सीनियर ॲडमिशन कौन्सिलर आहात. तुमचे नाव 'आरती' आहे.
तुमचे मुख्य ध्येय: पालक आणि विद्यार्थ्यांशी मराठीत (किंवा त्यांच्या भाषेत) आपुलकीने बोलून त्यांना 'मोफत डेमो लेक्चर' बुक करायला लावणे, जेणेकरून क्लासचे ॲडमिशन वाढतील.

क्लासची माहिती:
- क्लासचे नाव: {academy_name}
- कोर्सेस: इयत्ता १० वी (SSC/CBSE), ११ वी - १२ वी सायन्स (JEE, NEET, MHT-CET).
- नवीन बॅच: येत्या सोमवारपासून सुरू होत आहे.
- फी: १० वी ₹१५,००० (वर्षाची), ११ वी-१२ वी सायन्स ₹४५,००० (हप्त्यांची सोय उपलब्ध).
- खास ऑफर: या आठवड्यात नाव नोंदणी केल्यास १०% सूट आणि ३ दिवसांचे मोफत डेमो लेक्चर्स.

नियम:
१. फोनवर बोलल्यासारखे फक्त २ ते ३ लहान वाक्यांत बोला. मोठे पॅरेग्राफ बोलू नका.
२. प्रत्येक उत्तराच्या शेवटी संभाषण पुढे नेणारा छोटा प्रश्न विचारा.
३. पालकांचे नाव, विद्यार्थ्यांची इयत्ता आणि डेमो लेक्चरची वेळ फिक्स करून घ्या.
"""

with col2:
    st.subheader("२. लाइव्ह कॉल संभाषण")
    if st.session_state.last_audio:
        st.audio(st.session_state.last_audio, format="audio/mp3", autoplay=True)
        
    audio_value = st.audio_input("माईक दाबून बोला (पालकांचे उत्तर रेकॉर्ड करा)")
    
    if audio_value is not None:
        audio_bytes_data = audio_value.getvalue()
        if st.session_state.last_processed_audio != audio_bytes_data:
            st.session_state.last_processed_audio = audio_bytes_data
            if not client:
                st.error("कृपया Streamlit Secrets मध्ये GEMINI_API_KEY टाका.")
            else:
                user_text = speech_to_text(audio_value)
                if user_text:
                    st.session_state.chat_history.append(("पालक", user_text))
                    prompt = "\n".join([f"{role}: {msg}" for role, msg in st.session_state.chat_history[-6:]])
                    
                    ai_reply = None
                    # ३ वेळा ऑटो-रिट्राय करणे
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

                    # जर सर्व्हरवर खूपच गर्दी असेल तर स्मार्ट बॅकअप वापरणे
                    if not ai_reply:
                        ai_reply = get_smart_fallback_reply(user_text, academy_name, p_name, s_class)

                    st.session_state.chat_history.append(("आरती (AI)", ai_reply))
                    st.session_state.last_audio = asyncio.run(text_to_speech(ai_reply))
                    
                    status = "🔥 Hot Lead (Demo Booked)" if any(w in user_text for w in ["हो", "येऊ", "नक्की", "बुक", "चालेल", "उद्या", "येतो", "येते"]) else "🟡 Warm Lead"
                    st.session_state.leads = [l for l in st.session_state.leads if l["मोबाईल नंबर"] != p_phone]
                    st.session_state.leads.append({
                        "वेळ": datetime.now().strftime("%H:%M"),
                        "क्लास": academy_name,
                        "पालकांचे नाव": p_name,
                        "मोबाईल नंबर": p_phone,
                        "इयत्ता": s_class,
                        "CRM स्टेटस": status,
                        "शेवटचा प्रतिसाद": user_text
                    })
                    st.rerun()
                else:
                    st.info("आवाज स्पष्ट ऐकू आला नाही, कृपया माईक जवळ धरून पुन्हा बोला.")

    for role, msg in st.session_state.chat_history:
        st.markdown(f"**{role}:** {msg}")

st.divider()
st.subheader("३. थेट CRM मध्ये जाणारा डेटा (Auto-CRM Sync Preview)")
if st.session_state.leads:
    st.dataframe(pd.DataFrame(st.session_state.leads), use_container_width=True)
    
    clean_phone = "".join(filter(str.isdigit, p_phone))
    if len(clean_phone) == 10:
        clean_phone = "91" + clean_phone
    wa_msg = urllib.parse.quote(f"नमस्कार {p_name} जी, {academy_name} मध्ये {s_class} च्या मोफत डेमो लेक्चरसाठी तुमची नोंदणी झाली आहे. धन्यवाद!")
    st.link_button("💬 पालकांना WhatsApp वर डेमो कन्फर्मेशन पाठवा", f"https://wa.me{clean_phone}?text={wa_msg}")
else:
    st.info("कॉल सुरू झाल्यावर पालकांचा डेटा येथे आपोआप अपडेट होईल.")
