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
