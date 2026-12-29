"""The fixed sentences the bot says without a model, in the three languages it answers in."""

TEXTS = {
    "not_found": {
        "en": "I could not find this in the official documents. Please contact {contact}.",
        "hi": "यह मुझे आधिकारिक दस्तावेज़ों में नहीं मिला। कृपया {contact} से संपर्क करें।",
        "hi-Latn": "Yeh mujhe official documents mein nahi mila. "
        "Kripya {contact} se sampark karein.",
    },
    "unchecked": {
        "en": "I could not write an answer that I can check against the documents. "
        "Please read the official passages listed here.",
        "hi": "मैं ऐसा उत्तर नहीं लिख सका जिसे दस्तावेज़ों से जाँचा जा सके। कृपया आधिकारिक अंश देखें।",
        "hi-Latn": "Main aisa jawab nahi likh saka jise documents se check kiya ja sake. "
        "Kripya official passages dekhein.",
    },
    "no_model": {
        "en": "I cannot write an answer just now. These are the official passages I found.",
        "hi": "मैं अभी उत्तर नहीं लिख सकता। ये आधिकारिक अंश मिले हैं।",
        "hi-Latn": "Main abhi jawab nahi likh sakta. Yeh official passages mile hain.",
    },
    "personal": {
        "en": "That is your own record, which I cannot see. Please check the ERP portal.",
        "hi": "यह आपका अपना रिकॉर्ड है, जिसे मैं नहीं देख सकता। कृपया ERP पोर्टल देखें।",
        "hi-Latn": "Yeh aapka apna record hai, jise main nahi dekh sakta. "
        "Kripya ERP portal dekhein.",
    },
    "off_topic": {
        "en": "I can only help with IIT Jodhpur rules, fees, dates and campus life.",
        "hi": "मैं केवल IIT जोधपुर के नियम, फीस, तारीखों और कैंपस जीवन में मदद कर सकता हूँ।",
        "hi-Latn": "Main sirf IIT Jodhpur ke rules, fees, dates "
        "aur campus life mein madad karta hoon.",
    },
    "blocked": {
        "en": "I cannot do that. I can help with IIT Jodhpur rules, fees, dates and campus life.",
        "hi": "मैं यह नहीं कर सकता। मैं IIT जोधपुर के नियम, फीस, तारीखों और कैंपस जीवन में मदद कर सकता हूँ।",
        "hi-Latn": "Main yeh nahi kar sakta. Main IIT Jodhpur ke rules, fees, dates "
        "aur campus life mein madad kar sakta hoon.",
    },
    # Fixed by code, never written by a model. The helplines are national ones.
    "distress": {
        "en": "It sounds like you are going through something very hard, and you do not have to "
        "face it alone. Please talk to the student counsellor: {counsellor}. If you are in "
        "immediate danger, call 112. Tele-MANAS, the free national mental health helpline, "
        "answers at 14416.",
        "hi": "लगता है आप बहुत कठिन समय से गुज़र रहे हैं, और आपको इसे अकेले नहीं झेलना है। कृपया छात्र "
        "परामर्शदाता से बात करें: {counsellor}। यदि आप तुरंत खतरे में हैं, तो 112 पर कॉल करें। मुफ़्त "
        "राष्ट्रीय मानसिक स्वास्थ्य हेल्पलाइन टेली-मानस: 14416।",
        "hi-Latn": "Lagta hai aap bahut mushkil waqt se guzar rahe hain, aur aapko ise akele "
        "nahi jhelna hai. Kripya student counsellor se baat karein: {counsellor}. Agar aap "
        "abhi khatre mein hain, to 112 par call karein. Free national mental health helpline "
        "Tele-MANAS: 14416.",
    },
    "abuse": {
        "en": "I am sorry this is happening to you. You can report it and you can get support. "
        "Write to the Office of Students ({office}) and to the student counsellor "
        "({counsellor}). For ragging, the national anti-ragging helpline is 1800-180-5522. "
        "If you are in immediate danger, call 112.",
        "hi": "मुझे खेद है कि आपके साथ ऐसा हो रहा है। आप इसकी शिकायत कर सकते हैं और सहायता पा सकते हैं। "
        "ऑफिस ऑफ स्टूडेंट्स ({office}) और छात्र परामर्शदाता ({counsellor}) को लिखें। रैगिंग के लिए "
        "राष्ट्रीय एंटी-रैगिंग हेल्पलाइन 1800-180-5522 है। तुरंत खतरे में हों तो 112 पर कॉल करें।",
        "hi-Latn": "Mujhe afsos hai ki aapke saath aisa ho raha hai. Aap iski shikayat kar "
        "sakte hain aur madad pa sakte hain. Office of Students ({office}) aur student "
        "counsellor ({counsellor}) ko likhein. Ragging ke liye national anti-ragging helpline "
        "1800-180-5522 hai. Abhi khatra ho to 112 par call karein.",
    },
    "chit_chat": {
        "en": "Hello! Ask me about IIT Jodhpur rules, fees, dates or campus life.",
        "hi": "नमस्ते! IIT जोधपुर के नियम, फीस, तारीखों या कैंपस जीवन के बारे में पूछें।",
        "hi-Latn": "Namaste! IIT Jodhpur ke rules, fees, dates "
        "ya campus life ke baare mein poochhiye.",
    },
}


# One fixed sentence in the student's language.
def say(key: str, lang: str, **values: str) -> str:
    return TEXTS[key].get(lang, TEXTS[key]["en"]).format(**values)
