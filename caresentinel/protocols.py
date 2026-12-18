"""Versioned monitoring questionnaires and deterministic review evaluation."""

from math import isfinite
from statistics import mean, pstdev

from .store import Problem, encode, instant

CONDITIONS = {"oncology": "Oncology", "heart_failure": "Heart failure", "type2_diabetes": "Type 2 diabetes"}
SOURCES = {
    "oncology": "https://www.cancer.gov/about-cancer/treatment/side-effects/infection",
    "heart_failure": "https://www.heart.org/en/health-topics/heart-failure/warning-signs-of-heart-failure/managing-heart-failure-symptoms",
    "type2_diabetes": "https://www.cdc.gov/diabetes/diabetes-testing/monitoring-blood-sugar.html",
}
# Unit validation constrains encoding, not clinical plausibility or acuity.
UNITS = {"weight": "kg", "glucose": "mg/dL", "temperature": "Cel", "heart_rate": "/min",
         "spo2": "%", "systolic": "mm[Hg]", "diastolic": "mm[Hg]", "respiratory_rate": "/min",
         "activity": "steps"}


def question(key, kind, en, hi, mr, **options):
    return {"id": key, "type": kind, "labels": {"en": en, "hi": hi, "mr": mr}, **options}


CONCERN = question("concern", "boolean", "Would you like your care team to review a concern?",
                   "क्या आप चाहते हैं कि आपकी देखभाल टीम आपकी किसी चिंता पर ध्यान दे?",
                   "तुमच्या काळजी पथकाने एखाद्या समस्येचा आढावा घ्यावा असे तुम्हाला वाटते का?", required=True)
DETAIL = question("detail", "text", "What would you like the team to know?",
                  "आप टीम को क्या बताना चाहते हैं?", "तुम्हाला पथकाला काय सांगायचे आहे?", when={"concern": True})
ADHERENCE = question("medications_taken", "boolean", "Did you take your scheduled medication?",
                     "क्या आपने तय समय की दवा ली?", "तुम्ही नियोजित औषध घेतले का?")
QUESTIONS = {
    "oncology": [
        question("fever", "boolean", "Have you noticed a fever?", "क्या आपको बुखार महसूस हुआ?", "तुम्हाला ताप जाणवला का?"),
        question("pain_changed", "boolean", "Has your pain changed?", "क्या आपके दर्द में बदलाव आया है?", "तुमच्या वेदनेत बदल झाला आहे का?"),
        question("temperature", "number", "Temperature (°C), if measured", "तापमान (°C), यदि मापा हो", "तापमान (°C), मोजले असल्यास", unit="Cel"),
    ],
    "heart_failure": [
        question("breathlessness", "boolean", "Has your breathlessness increased?", "क्या आपकी सांस फूलने की समस्या बढ़ी है?", "तुमचा श्वास लागण्याचा त्रास वाढला आहे का?"),
        question("swelling", "boolean", "Have you noticed new swelling?", "क्या आपको नई सूजन दिखाई दी है?", "तुम्हाला नवीन सूज दिसली आहे का?"),
        question("weight", "number", "Weight (kg), if measured", "वज़न (किलो), यदि मापा हो", "वजन (किलो), मोजले असल्यास", unit="kg"),
    ],
    "type2_diabetes": [
        question("glucose_measured", "boolean", "Did you measure your blood glucose?", "क्या आपने रक्त शर्करा मापी?", "तुम्ही रक्तातील साखर मोजली का?"),
        question("glucose", "number", "Blood glucose (mg/dL)", "रक्त शर्करा (mg/dL)", "रक्तातील साखर (mg/dL)", unit="mg/dL", when={"glucose_measured": True}),
        question("glucose_context", "choice", "When was it measured?", "इसे कब मापा गया?", "ती कधी मोजली?",
                 options={"fasting": {"en": "Fasting", "hi": "खाली पेट", "mr": "उपाशीपोटी"},
                          "after_meal": {"en": "After a meal", "hi": "भोजन के बाद", "mr": "जेवणानंतर"},
                          "unknown": {"en": "Unknown", "hi": "अज्ञात", "mr": "माहित नाही"}},
                 when={"glucose_measured": True}),
    ],
}


def snapshot(condition, extra=None):
    questions = [*QUESTIONS[condition], ADHERENCE, CONCERN, DETAIL]
    if extra:
        questions.append(question("plan_note", "text", extra, extra, extra))
    return {"condition": condition, "version": "2026.12.1", "source": SOURCES[condition], "questions": questions}


def policy(condition, doctor, approved_at, synthetic, mode, limits=None):
    fields = {"oncology": ["fever", "pain_changed"], "heart_failure": ["breathlessness", "swelling"],
              "type2_diabetes": []}
    rules = [{"id": "patient-requested-review", "all": {"concern": True}, "priority": 1,
              "explanation": "The patient requested a care-team review."}]
    if mode == "synthetic":
        if not synthetic:
            raise Problem(422, "Synthetic policies require a synthetic patient")
        signals = fields[condition]
        if signals:
            rules.append({"id": "synthetic-combined-symptoms", "all": dict.fromkeys(signals, True),
                          "priority": 2, "explanation": "The synthetic scenario reported both tracked symptoms."})
    return {"version": "2026.12.1", "approved_by": doctor, "effective": approved_at,
            "source": SOURCES[condition], "mode": mode, "rules": rules, "limits": limits or []}


def measurement(metric, value, unit):
    if metric not in UNITS or type(value) not in (int, float) or abs(value) > 1e9 or not isfinite(value):
        raise Problem(422, "Invalid measurement")
    if metric == "weight" and unit == "lb":
        value = value * 0.45359237
    elif metric == "temperature" and unit == "[degF]":
        value = (value - 32) * 5 / 9
    elif metric == "glucose" and unit == "mmol/L":
        value *= 18.0182
    elif unit != UNITS[metric]:
        raise Problem(422, "Unsupported measurement unit")
    if (metric != "temperature" and value < 0) or (metric == "spo2" and value > 100):
        raise Problem(422, "Measurement is outside the encoding range")
    return value, UNITS[metric]


def validate_answers(template, raw):
    if not isinstance(raw, dict):
        raise Problem(422, "answers must be an object")
    keys = {q["id"] for q in template["questions"]}
    if raw.keys() - keys:
        raise Problem(422, "Unknown questionnaire response")
    answers, expected = {}, 0
    for q in template["questions"]:
        key, kind = q["id"], q["type"]
        enabled = all(answers.get(k) == v for k, v in q.get("when", {}).items())
        if not enabled:
            if key in raw:
                raise Problem(422, "A conditional question is unavailable")
            continue
        expected += 1
        if key not in raw or raw[key] is None:
            if q.get("required"):
                raise Problem(422, f"{key} requires an answer")
            continue
        answer = raw[key]
        if kind == "number":
            answer, _ = measurement(key, answer, q["unit"])
        elif kind == "boolean" and type(answer) is not bool:
            raise Problem(422, f"{key} requires yes or no")
        elif kind == "text" and (not isinstance(answer, str) or not answer.strip() or len(answer) > 2000):
            raise Problem(422, f"{key} requires 1–2000 characters")
        elif kind == "choice" and (not isinstance(answer, str) or answer not in q["options"]):
            raise Problem(422, f"{key} requires a listed choice")
        answers[key] = answer
    return answers, {"answered": len(answers), "shown": expected}


def evaluate(protocol, answers, completeness, history, when):
    triggers = [r for r in protocol["rules"] if all(answers.get(k) is v for k, v in r["all"].items())]
    trends = []
    for metric, observations in history.items():
        current = answers[metric]
        values = [item["value"] for item in observations]
        if not values:
            continue
        elapsed = (instant(when, "timestamp") - instant(observations[0]["effective"], "effective")).total_seconds() / 86400
        trends.append({"metric": metric, "previous_count": len(values), "window_days": 30,
                       "rolling_mean": mean([current, *values[:6]]), "previous_variability": pstdev(values),
                       "baseline_deviation": current - mean(values), "latest_change": current - values[0],
                       "change_per_day": (current - values[0]) / elapsed if elapsed >= 1/24 else None,
                       "unit": UNITS[metric], "source": observations[0]["source"]})
    for limit in protocol["limits"]:
        value = answers.get(limit["metric"])
        if value is None:
            continue
        breached = value < limit["value"] if limit["operator"] == "below" else value > limit["value"]
        if breached:
            triggers.append({"id": limit["id"], "priority": 2, "explanation": limit["reason"],
                             "source": limit["source"], "value": value, "unit": UNITS[limit["metric"]]})
    priority = max((t["priority"] for t in triggers), default=0)
    category = "priority_review" if priority == 2 else "review_requested" if priority else "routine_monitoring"
    explanation = " ".join(t["explanation"] for t in triggers) or "No review rule matched this submission."
    if not triggers and completeness["answered"] <= 1:
        category = "insufficient_data"
        explanation = "No additional monitoring observations were supplied."
    return {"protocol_version": protocol["version"], "policy_mode": protocol["mode"], "assessed": when,
            "rules": triggers, "trends": trends, "completeness": completeness, "priority": priority,
            "category": category, "supporting_answers": answers, "model_output": None,
            "explanation": explanation}
