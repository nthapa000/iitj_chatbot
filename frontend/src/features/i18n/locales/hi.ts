import type { en } from "./en";

// Hindi UI text; the type makes the compiler reject a missing or extra key.
export const hi: Record<keyof typeof en, string> = {
  "chat.empty": "IIT जोधपुर के नियमों, फीस, समय-सीमा या प्रक्रियाओं के बारे में कोई भी सवाल पूछें।",
  "chat.thinking": "सोच रहा हूँ…",
  "chat.unverified": "संख्याएँ अभी जाँची नहीं गई हैं: कृपया स्रोतों में पुष्टि करें।",
  "chat.sources": "स्रोत",
  "chat.page": "पृष्ठ {{page}}",
  "chat.retry": "फिर से कोशिश करें",
  "chat.placeholder": "अपना सवाल लिखें",
  "chat.inputLabel": "आपका सवाल",
  "chat.send": "भेजें",
  "chat.stop": "रोकें",
  "chat.errorGeneric": "कुछ गड़बड़ हो गई। कृपया फिर से कोशिश करें।",
  "cohort.notSet": "बैच: तय नहीं",
  "footer.unofficial": "अनौपचारिक छात्र प्रोजेक्ट",
  "language.label": "भाषा",
  "notFound.message": "पेज नहीं मिला।",
};
