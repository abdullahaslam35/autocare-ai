"""Natural conversational explanation synthesizer grounded strictly in verified evidence.

Produces human-readable, mechanic-style prose (never rigid JSON/templates) that
distinguishes between confirmed findings, likely explanations, other possibilities,
and missing information, while preserving safety-critical guidance.
"""
from __future__ import annotations

from autocare.stage_02_loaders.language import LANG_ROMAN_UR, LANG_UR


_SAFETY_WORDS = (
    "brake", "steering", "overheat", "airbag", "smoke", "fire", "stalling",
    "بریک", "اسٹیئرنگ", "گرم", "دھواں", "ایئر بیگ",
    "garam", "dhuan",
)


def _has_safety_concern(query: str, triage) -> bool:
    q = (query or "").lower()
    if any(w in q for w in _SAFETY_WORDS):
        return True
    if triage and (getattr(triage, "urgency", None) == "critical" or getattr(triage, "safety_flags", None)):
        return True
    return False


def build_conversational_explanation(
    *,
    query: str,
    language: str,
    vehicle_label: str,
    status: str,
    claims: list,
    chains: list[str] | None = None,
    triage=None,
    abstention_message: str = "",
) -> str:
    """Synthesize a natural, conversational explanation from verified RAG outputs."""
    chains = chains or []
    safety_needed = _has_safety_concern(query, triage)

    if status != "answered" or not claims:
        if language == LANG_UR:
            parts = [
                f"آپ کی گاڑی ({vehicle_label}) کے بارے میں جو علامت آپ نے بتائی ہے، اس پر ہمارے پاس موجود مینوئل اور ریکارڈ میں ابھی اتنی مضبوط شہادت نہیں ملی کہ کسی ایک خرابی کی تصدیق کی جا سکے۔",
            ]
            if abstention_message:
                parts.append(abstention_message)
            if safety_needed:
                parts.append("چونکہ یہ مسئلہ بریک، اسٹیئرنگ یا انجن کے زیادہ گرم ہونے سے جڑا ہو سکتا ہے، اس لیے گاڑی چلانے سے گریز کریں اور کسی مستند مکینک سے فوری معائنہ کروائیں۔")
            else:
                parts.append("مزید درست رہنمائی کے لیے یہ بتائیں کہ آواز یا مسئلہ کب شروع ہوا، گاڑی کی رفتار کیا تھی، اور کیا ڈیش بورڈ پر کوئی وارننگ لائٹ آن ہے۔")
            return " ".join(parts)

        if language == LANG_ROMAN_UR:
            parts = [
                f"Aap ne apni {vehicle_label} ke baare mein jo masla bataya hai, us par hamare paas mojood manual aur verified records mein abhi itni pakki maloomat nahi mili ke kisi ek wajah ko confirm kaha ja sake.",
            ]
            if safety_needed:
                parts.append("Chunke yeh symptom brakes, steering ya overheating jaise safety-critical hisse se jura ho sakta hai, is liye risk na lein aur kisi qareebi experienced mechanic se foran check karwayein.")
            else:
                parts.append("Behtar rehnumai ke liye yeh zaroor batayein ke yeh masla kab aur kis speed par hota hai, aur kya dashboard par koi warning light ya OBD code aa raha hai.")
            return " ".join(parts)

        parts = [
            f"Based on what you described for your {vehicle_label}, the verified manual and mechanic records we checked do not yet give enough direct evidence to confirm a specific fault.",
        ]
        if safety_needed:
            parts.append(
                "Because your symptoms could involve a safety-critical system such as brakes, steering, overheating, or airbags, avoid pushing the vehicle hard and have a qualified mechanic inspect it before driving further."
            )
        else:
            parts.append(
                "To narrow this down, it would help to know when the symptom started, whether any dashboard warning lights are on, and whether it changes with speed, braking, or acceleration."
            )
        return " ".join(parts)

    # Answered path: weave verified claims + KG causal context naturally without rigid headings
    claim_texts = [getattr(c, "text", str(c)).strip().rstrip(".") for c in claims if getattr(c, "text", "").strip()]
    lead = claim_texts[0] + "." if claim_texts else ""
    supporting = " ".join(t + "." for t in claim_texts[1:3])

    if language == LANG_UR:
        paragraphs = [
            f"آپ کی {vehicle_label} کی علامت کو دیکھتے ہوئے، مینوئل اور تکنیکی ریکارڈ کے مطابق سب سے اہم بات یہ ہے کہ {lead}",
        ]
        if supporting:
            paragraphs.append(f"اس کے ساتھ ساتھ ایک اور ممکنہ پہلو یہ بھی ہو سکتا ہے: {supporting}")
        if chains:
            paragraphs.append(f"ممکنہ تکنیکی تعلق ({chains[0]}) کی طرف بھی اشارہ ملتا ہے، تاہم حتمی تصدیق فزیکل معائنے کے بعد ہی ہو سکتی ہے۔")
        if safety_needed:
            paragraphs.append("حفاظت کے پیش نظر، اگر آواز یا علامت تیز ہو یا وارننگ لائٹ روشن ہو تو گاڑی کو زیادہ زور نہ دیں اور جلد از جلد مستند مکینک سے چیک کروائیں۔")
        else:
            paragraphs.append("سب سے پہلے بنیادی چیک کروائیں اور اگر مسئلہ برقرار رہے تو ورکشاپ میں مکمل معائنہ کروا لیں۔")
        return " ".join(paragraphs)

    if language == LANG_ROMAN_UR:
        paragraphs = [
            f"Aap ki {vehicle_label} ke symptom ko dekhte hue, verified manual aur records ke mutabiq sab se pehle yeh samajhna zaroori hai: {lead}",
        ]
        if supporting:
            paragraphs.append(f"Is ke ilawa yeh mumkin wajoohaat bhi ho sakti hain: {supporting}")
        if chains:
            paragraphs.append(f"Technical trace ke mutabiq is ka talluq is chain se bhi ban sakta hai ({chains[0]}), lekin asal wajah physical inspection ke baad hi confirm hogi.")
        if safety_needed:
            paragraphs.append("Kyunke yeh safety se jura mamla ho sakta hai, agar awaz tez ho ya warning light aa rahi ho to gaari chalana jari na rakhein aur kisi reliable mechanic se check karwayein.")
        else:
            paragraphs.append("Sab se pehle basic inspection aur relevant codes check karwayein taake ghalat part change karne se bacha ja sake.")
        return " ".join(paragraphs)

    # English natural conversational output
    paragraphs = [
        f"Looking at what you're experiencing with your {vehicle_label}, one likely explanation from the verified reference material is that {lead[0].lower() + lead[1:] if len(lead) > 1 else lead}",
    ]
    if supporting:
        paragraphs.append(f"Depending on what is happening under load or during driving, another possibility to keep in mind is: {supporting}")
    if chains:
        paragraphs.append(f"There is also a related causal link worth checking ({chains[0]}), though this is a possibility rather than a confirmed fault until inspected.")
    if safety_needed:
        paragraphs.append(
            "Because this could affect safe driving—especially around braking, steering, or engine temperature—avoid stressing the vehicle and have a qualified mechanic inspect it promptly if the symptom continues or warning lights appear."
        )
    else:
        paragraphs.append(
            "As a sensible first step, check the straightforward items mentioned above and scan for any stored fault codes before replacing parts."
        )
    return " ".join(paragraphs)
