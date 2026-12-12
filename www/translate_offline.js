// Offline-first 4-way translator (Tamil <-> English, Telugu <-> English) with Tanglish/Tenglish support.
(function (global) {
  "use strict";

  const PHRASES = {
    "ta-IN|en-IN": {
      "வணக்கம்": "Hello",
      "vanakkam": "Hello",
      "காலை வணக்கம்": "Good morning",
      "kaalai vanakkam": "Good morning",
      "மாலை வணக்கம்": "Good evening",
      "இரவு வணக்கம்": "Good night",
      "நன்றி": "Thank you",
      "romba nandri": "Thank you very much",
      "nandri": "Thank you",
      "எப்படி இருக்கீங்க": "How are you?",
      "எப்படி இருக்கிறீர்கள்": "How are you?",
      "eppadi irukkeenga": "How are you?",
      "epdi irukinga": "How are you?",
      "நான் நல்லா இருக்கேன்": "I am fine",
      "nalla irukken": "I am fine",
      "ஆமாம்": "Yes",
      "aamam": "Yes",
      "இல்லை": "No",
      "illai": "No",
      "illa": "No",
      "தயவுசெய்து": "Please",
      "மன்னிக்கவும்": "Sorry / Excuse me",
      "பரவாயில்லை": "It is okay / No problem",
      "எனக்கு உதவி வேண்டும்": "I need help",
      "உதவி செய்யுங்கள்": "Please help",
      "எவ்வளவு": "How much?",
      "evvalavu": "How much?",
      "இது எவ்வளவு": "How much is this?",
      "எங்கே போக வேண்டும்": "Where do I need to go?",
      "நான் வீட்டுக்கு போகிறேன்": "I am going home",
      "கோவிலுக்கு போகணும்": "Need to go to the temple",
      "kovilukku poganum": "Need to go to the temple",
      "எனக்கு தண்ணீர் வேண்டும்": "I want water",
      "சாப்பிட்டீங்களா": "Did you eat?",
      "saaptingala": "Did you eat?",
      "நான் சாப்பிட்டேன்": "I ate",
      "புரியவில்லை": "I do not understand",
      "puriyala": "I do not understand",
      "மெதுவாக பேசுங்கள்": "Please speak slowly",
      "என் பெயர்": "My name is",
      "இப்போது நேரம் என்ன": "What time is it now?",
      "நாளை வாருங்கள்": "Come tomorrow",
      "உடம்பு சரியில்லை": "Not feeling well",
      "மருத்துவமனை எங்கே": "Where is the hospital?"
    },
    "en-IN|ta-IN": {
      "hello": "வணக்கம்",
      "hi": "வணக்கம்",
      "good morning": "காலை வணக்கம்",
      "good afternoon": "மதிய வணக்கம்",
      "good evening": "மாலை வணக்கம்",
      "good night": "இரவு வணக்கம்",
      "thank you": "நன்றி",
      "thank you very much": "மிக்க நன்றி",
      "thanks": "நன்றி",
      "how are you": "எப்படி இருக்கிறீர்கள்?",
      "i am fine": "நான் நன்றாக இருக்கிறேன்",
      "yes": "ஆமாம்",
      "no": "இல்லை",
      "please": "தயவுசெய்து",
      "sorry": "மன்னிக்கவும்",
      "excuse me": "மன்னிக்கவும்",
      "no problem": "பரவாயில்லை",
      "it is okay": "பரவாயில்லை",
      "i need help": "எனக்கு உதவி வேண்டும்",
      "please help": "உதவி செய்யுங்கள்",
      "how much": "எவ்வளவு?",
      "how much is this": "இது எவ்வளவு?",
      "where is": "எங்கே உள்ளது?",
      "i am going home": "நான் வீட்டுக்கு போகிறேன்",
      "need to go to the temple": "கோவிலுக்கு போக வேண்டும்",
      "i want water": "எனக்கு தண்ணீர் வேண்டும்",
      "did you eat": "சாப்பிட்டீங்களா?",
      "i ate": "நான் சாப்பிட்டேன்",
      "i do not understand": "எனக்கு புரியவில்லை",
      "please speak slowly": "மெதுவாக பேசுங்கள்",
      "my name is": "என் பெயர்",
      "what time is it": "இப்போது நேரம் என்ன?",
      "come tomorrow": "நாளை வாருங்கள்",
      "not feeling well": "உடம்பு சரியில்லை",
      "where is the hospital": "மருத்துவமனை எங்கே?"
    },
    "te-IN|en-IN": {
      "నమస్కారం": "Hello",
      "namaskaram": "Hello",
      "శుభోదయం": "Good morning",
      "శుభ రాత్రి": "Good night",
      "ధన్యవాదాలు": "Thank you",
      "dhanyavadalu": "Thank you",
      "ఎలా ఉన్నారు": "How are you?",
      "ela unnaru": "How are you?",
      "నేను బాగున్నాను": "I am fine",
      "nenu bagunnanu": "I am fine",
      "అవును": "Yes",
      "avunu": "Yes",
      "కాదు": "No",
      "లేదు": "No / Not available",
      "ledu": "No",
      "దయచేసి": "Please",
      "క్షమించండి": "Sorry / Excuse me",
      "పర్వాలేదు": "It is okay / No problem",
      "నాకు సహాయం కావాలి": "I need help",
      "సహాయం చేయండి": "Please help",
      "ఎంత": "How much?",
      "entha": "How much?",
      "ఇది ఎంత": "How much is this?",
      "నేను ఇంటికి వెళ్తున్నాను": "I am going home",
      "గుడికి వెళ్ళాలి": "Need to go to the temple",
      "gudiki vellali": "Need to go to the temple",
      "నాకు నీళ్ళు కావాలి": "I want water",
      "తిన్నారా": "Did you eat?",
      "thinnara": "Did you eat?",
      "నేను తిన్నాను": "I ate",
      "అర్థం కాలేదు": "I do not understand",
      "ardham kaledu": "I do not understand",
      "నెమ్మదిగా మాట్లాడండి": "Please speak slowly",
      "నా పేరు": "My name is",
      "ఇప్పుడు సమయం ఎంత": "What time is it now?",
      "రేపు రండి": "Come tomorrow",
      "ఆరోగ్యం బాగాలేదు": "Not feeling well",
      "ఆసుపత్రి ఎక్కడ ఉంది": "Where is the hospital?"
    },
    "en-IN|te-IN": {
      "hello": "నమస్కారం",
      "hi": "నమస్కారం",
      "good morning": "శుభోదయం",
      "good night": "శుభ రాత్రి",
      "thank you": "ధన్యవాదాలు",
      "thanks": "ధన్యవాదాలు",
      "how are you": "ఎలా ఉన్నారు?",
      "i am fine": "నేను బాగున్నాను",
      "yes": "అవును",
      "no": "కాదు",
      "please": "దయచేసి",
      "sorry": "క్షమించండి",
      "excuse me": "క్షమించండి",
      "no problem": "పర్వాలేదు",
      "it is okay": "పర్వాలేదు",
      "i need help": "నాకు సహాయం కావాలి",
      "please help": "సహాయం చేయండి",
      "how much": "ఎంత?",
      "how much is this": "ఇది ఎంత?",
      "where is": "ఎక్కడ ఉంది?",
      "i am going home": "నేను ఇంటికి వెళ్తున్నాను",
      "need to go to the temple": "గుడికి వెళ్ళాలి",
      "i want water": "నాకు నీళ్ళు కావాలి",
      "did you eat": "తిన్నారా?",
      "i ate": "నేను తిన్నాను",
      "i do not understand": "అర్థం కాలేదు",
      "please speak slowly": "నెమ్మదిగా మాట్లాడండి",
      "my name is": "నా పేరు",
      "what time is it": "ఇప్పుడు సమయం ఎంత?",
      "come tomorrow": "రేపు రండి",
      "not feeling well": "ఆరోగ్యం బాగాలేదు",
      "where is the hospital": "ఆసుపత్రి ఎక్కడ ఉంది?"
    }
  };

  // Word-level fallback dictionaries (supports Tamil/Tanglish/Telugu/Tenglish/English).
  const WORDS = {
    "ta-IN|en-IN": {
      "நான்": "I", "naan": "I", "என்": "my", "எனக்கு": "to me", "enakku": "to me",
      "நீங்கள்": "you", "neenga": "you", "உங்களுக்கு": "to you", "நாம்": "we",
      "அவர்": "he/she", "இது": "this", "idhu": "this", "அது": "that", "adhu": "that",
      "இன்று": "today", "இன்னைக்கு": "today", "innaki": "today", "inniku": "today",
      "நாளை": "tomorrow", "நாளைக்கு": "tomorrow", "naalaikku": "tomorrow", "naalaiku": "tomorrow",
      "நேற்று": "yesterday", "netru": "yesterday", "nethu": "yesterday",
      "இப்போது": "now", "ippo": "now", "பிறகு": "later", "காலை": "morning", "மாலை": "evening", "இரவு": "night",
      "வீடு": "home", "வீட்டுக்கு": "to home", "veedu": "home", "veetukku": "to home",
      "கோவில்": "temple", "கோவிலுக்கு": "to temple", "kovil": "temple", "kovilukku": "to temple",
      "வேலை": "work", "velai": "work", "கடை": "shop", "மருத்துவமனை": "hospital", "மருந்து": "medicine",
      "தண்ணீர்": "water", "thanneer": "water", "thannee": "water", "சாப்பாடு": "food", "saappaadu": "food",
      "பணம்": "money", "panam": "money", "உதவி": "help", "udhavi": "help",
      "பஸ்": "bus", "ரயில்": "train", "வண்டி": "vehicle", "கார்": "car",
      "நல்லது": "good", "nalla": "good", "கெட்டது": "bad", "பெரிய": "big", "சிறிய": "small",
      "வேண்டும்": "need/want", "vendum": "want", "venum": "want",
      "வேண்டாம்": "do not want", "vendam": "do not want", "venam": "do not want",
      "போகணும்": "must go", "poganum": "must go", "போகிறேன்": "going", "pogiren": "going",
      "வா": "come", "வாருங்கள்": "please come", "வந்தேன்": "came", "vandhen": "came",
      "செய்": "do", "பண்ணு": "do", "எங்கே": "where", "enga": "where", "எப்போது": "when", "eppo": "when", "eppa": "when",
      "என்ன": "what", "enna": "what", "ஏன்": "why", "yen": "why", "யார்": "who", "yaar": "who",
      "எப்படி": "how", "eppadi": "how", "எவ்வளவு": "how much", "evvalavu": "how much",
      "சரி": "okay", "sari": "okay", "மற்றும்": "and", "மட்டுமே": "only", "பெயர்": "name", "நேரம்": "time", "நாள்": "day"
    },
    "en-IN|ta-IN": {
      "i": "நான்", "my": "என்", "me": "எனக்கு", "you": "நீங்கள்", "your": "உங்கள்", "we": "நாம்",
      "this": "இது", "that": "அது", "here": "இங்கே", "there": "அங்கே",
      "today": "இன்று", "tomorrow": "நாளை", "yesterday": "நேற்று", "now": "இப்போது", "later": "பிறகு",
      "morning": "காலை", "afternoon": "மதியம்", "evening": "மாலை", "night": "இரவு",
      "home": "வீடு", "house": "வீடு", "temple": "கோவில்", "work": "வேலை", "shop": "கடை",
      "hospital": "மருத்துவமனை", "doctor": "மருத்துவர்", "medicine": "மருந்து",
      "water": "தண்ணீர்", "food": "சாப்பாடு", "coffee": "காபி", "tea": "தேநீர்", "milk": "பால்",
      "money": "பணம்", "help": "உதவி", "bus": "பஸ்", "train": "ரயில்", "car": "கார்", "road": "சாலை",
      "good": "நல்ல", "bad": "மோசமான", "big": "பெரிய", "small": "சிறிய", "hot": "சூடான", "cold": "குளிர்ந்த",
      "want": "வேண்டும்", "need": "வேண்டும்", "go": "போ", "going": "போகிறேன்", "come": "வாருங்கள்",
      "eat": "சாப்பிடு", "drink": "குடி", "sleep": "தூங்கு", "call": "அழை", "wait": "காத்திரு",
      "where": "எங்கே", "when": "எப்போது", "what": "என்ன", "why": "ஏன்", "who": "யார்", "how": "எப்படி",
      "okay": "சரி", "ok": "சரி", "and": "மற்றும்", "name": "பெயர்", "time": "நேரம்", "day": "நாள்",
      "give": "கொடுங்கள்", "take": "எடுங்கள்", "buy": "வாங்கு", "pay": "செலுத்து"
    },
    "te-IN|en-IN": {
      "నేను": "I", "nenu": "I", "నా": "my", "నాకు": "to me", "naku": "to me", "naaku": "to me",
      "మీరు": "you", "meeru": "you", "మీకు": "to you", "meeku": "to you", "మేము": "we",
      "ఇది": "this", "idi": "this", "అది": "that", "adi": "that",
      "ఇవాళ": "today", "ఈరోజు": "today", "ivala": "today", "ivvala": "today", "eeroju": "today",
      "రేపు": "tomorrow", "repu": "tomorrow", "నిన్న": "yesterday", "ninna": "yesterday",
      "ఇప్పుడు": "now", "ippudu": "now", "తర్వాత": "later", "ఉదయం": "morning", "సాయంత్రం": "evening", "రాత్రి": "night",
      "ఇల్లు": "home", "ఇంటికి": "to home", "illu": "home", "intiki": "to home",
      "గుడి": "temple", "గుడికి": "to temple", "gudi": "temple", "gudiki": "to temple",
      "పని": "work", "pani": "work", "దుకాణం": "shop", "ఆసుపత్రి": "hospital", "మందు": "medicine",
      "నీళ్ళు": "water", "neellu": "water", "భోజనం": "food", "bhojanam": "food",
      "డబ్బు": "money", "dabbu": "money", "సహాయం": "help", "sahayam": "help",
      "బస్సు": "bus", "రైలు": "train", "కారు": "car",
      "మంచిది": "good", "manchidi": "good", "చెడ్డది": "bad", "పెద్ద": "big", "చిన్న": "small",
      "కావాలి": "want/need", "kavali": "want/need", "వద్దు": "do not want", "vaddu": "do not want",
      "వెళ్ళాలి": "must go", "vellali": "must go", "వెళ్తున్నాను": "going", "velthunnanu": "going",
      "రా": "come", "రండి": "please come", "వచ్చాను": "came", "vachanu": "came",
      "చేయి": "do", "ఎక్కడ": "where", "ekkada": "where", "ఎప్పుడు": "when", "eppudu": "when",
      "ఏమి": "what", "ఏమిటి": "what", "emi": "what", "enti": "what", "ఎందుకు": "why", "enduku": "why",
      "ఎవరు": "who", "evaru": "who", "ఎలా": "how", "ela": "how", "ఎంత": "how much", "entha": "how much",
      "సరే": "okay", "sare": "okay", "మరియు": "and", "పేరు": "name", "సమయం": "time", "రోజు": "day"
    },
    "en-IN|te-IN": {
      "i": "నేను", "my": "నా", "me": "నాకు", "you": "మీరు", "your": "మీ", "we": "మేము",
      "this": "ఇది", "that": "అది", "here": "ఇక్కడ", "there": "అక్కడ",
      "today": "ఈరోజు", "tomorrow": "రేపు", "yesterday": "నిన్న", "now": "ఇప్పుడు", "later": "తర్వాత",
      "morning": "ఉదయం", "afternoon": "మధ్యాహ్నం", "evening": "సాయంత్రం", "night": "రాత్రి",
      "home": "ఇల్లు", "house": "ఇల్లు", "temple": "గుడి", "work": "పని", "shop": "దుకాణం",
      "hospital": "ఆసుపత్రి", "doctor": "వైద్యుడు", "medicine": "మందు",
      "water": "నీళ్ళు", "food": "భోజనం", "coffee": "కాఫీ", "tea": "టీ", "milk": "పాలు",
      "money": "డబ్బు", "help": "సహాయం", "bus": "బస్సు", "train": "రైలు", "car": "కారు", "road": "రోడ్డు",
      "good": "మంచి", "bad": "చెడ్డ", "big": "పెద్ద", "small": "చిన్న", "hot": "వేడి", "cold": "చల్లని",
      "want": "కావాలి", "need": "కావాలి", "go": "వెళ్ళు", "going": "వెళ్తున్నాను", "come": "రండి",
      "eat": "తిను", "drink": "తాగు", "sleep": "నిద్రపో", "call": "పిలువు", "wait": "ఆగు",
      "where": "ఎక్కడ", "when": "ఎప్పుడు", "what": "ఏమిటి", "why": "ఎందుకు", "who": "ఎవరు", "how": "ఎలా",
      "okay": "సరే", "ok": "సరే", "and": "మరియు", "name": "పేరు", "time": "సమయం", "day": "రోజు",
      "give": "ఇవ్వండి", "take": "తీసుకోండి", "buy": "కొను", "pay": "చెల్లించు"
    }
  };

  function cleanText(s) {
    return String(s || "").trim().replace(/\s+/g, " ").replace(/[.?!,।]+$/g, "").trim();
  }

  function translateClause(clause, pairKey) {
    const phrases = PHRASES[pairKey] || {};
    const words = WORDS[pairKey] || {};
    const norm = cleanText(clause);
    if (!norm) return { text: "", matched: 0, total: 0, exact: false };

    const exactHit = phrases[norm] || phrases[norm.toLowerCase()];
    if (exactHit) return { text: exactHit, matched: 1, total: 1, exact: true };

    const tokens = norm.split(/\s+/);
    const out = [];
    let i = 0;
    let matched = 0;
    while (i < tokens.length) {
      let found = false;
      for (let len = Math.min(4, tokens.length - i); len >= 2; len--) {
        const sub = tokens.slice(i, i + len).join(" ");
        const stripped = cleanText(sub);
        const hit = phrases[stripped] || phrases[stripped.toLowerCase()];
        if (hit) {
          out.push(hit);
          matched += len;
          i += len;
          found = true;
          break;
        }
      }
      if (found) continue;

      const raw = tokens[i];
      const key = raw.replace(/^["'([{\s]+|["')\].,?!;:\s]+$/g, "");
      const hit = words[key] || words[key.toLowerCase()];
      if (hit) {
        out.push(hit);
        matched += 1;
      } else {
        out.push(raw);
      }
      i += 1;
    }
    return { text: out.join(" "), matched, total: tokens.length, exact: false };
  }

  function translate(text, srcLang, tgtLang) {
    const pairKey = srcLang + "|" + tgtLang;
    const input = String(text || "").trim();
    if (!input) return { text: "", mode: "none", matched: 0, total: 0 };

    const whole = translateClause(input, pairKey);
    if (whole.exact) {
      return { text: whole.text, mode: "phrase", matched: whole.matched, total: whole.total };
    }

    const parts = input.split(/(?<=[.?!,\n])\s+/);
    if (parts.length > 1) {
      let matched = 0;
      let total = 0;
      const outParts = parts.map((p) => {
        const res = translateClause(p, pairKey);
        matched += res.matched;
        total += res.total;
        return res.text || p;
      });
      if (matched > 0) {
        return { text: outParts.join(" "), mode: "words", matched, total };
      }
      return { text: "", mode: "none", matched: 0, total };
    }

    if (whole.matched > 0) {
      return { text: whole.text, mode: "words", matched: whole.matched, total: whole.total };
    }
    return { text: "", mode: "none", matched: 0, total: whole.total };
  }

  global.BestPATranslateOffline = { translate: translate };
})(window);
