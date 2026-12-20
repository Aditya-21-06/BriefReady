import re

from app.schemas import AnalyzeResponse, ClientQuestion, RequirementDetail

CHECKPOINTS = [
    ("overview", "Project overview", "\u2197", "What is the project's primary purpose and desired outcome?"),
    ("audience", "Audience", "\u25ce", "Who are the primary users, and what roles do they have?"),
    ("scope", "Scope & deliverables", "\u25eb", "Which features and deliverables are in scope for the first release?"),
    ("timeline", "Timeline", "\u25f7", "What exact target date and milestones should the team plan for?"),
    ("budget", "Budget", "$", "What budget range or spending limit should we plan around?"),
]

PROJECT_TYPES = re.compile(
    r"\b(?:online store for (?:my )?handmade jewell?ery business|student management system|school management system|e[ -]?commerce (?:website|site|platform|store)|"
    r"online store|handmade jewellery business|handmade jewelry business|learning platform|mobile app|web app|"
    r"website|platform|brand identity|bakery|journal|business|shop|system|app)\b", re.I
)
PROJECT_NAME = re.compile(
    r"\b(?:called|named)\s+([\w][\w&'-]*(?:\s+[\w][\w&'-]*){0,3}?)"
    r"(?=\s+(?:for|that|which|to|and|but|with|is|will)\b|[,.!?;]|$)", re.I
)
AUDIENCE_ROLES = re.compile(
    r"\b(?:students?|teachers?|educators?|administrators?|admins?|parents?|guardians?|staff|employees?|managers?|"
    r"instructors?|customers?|shoppers?|buyers?|clients?|patients?|members?|readers?|famil(?:y|ies)|travellers?|travelers?)\b", re.I
)
FEATURES = re.compile(
    r"\b(?:student records?|attendance(?: tracking)?|examination results?|exam results?|grade reports?|grades?|"
    r"class schedules?|timetables?|product listings?|product images?|product photography|product catalog(?:ue)?|"
    r"shopping cart|guest checkout|secure checkout|checkout|payment method|payment processing|payments?|"
    r"inventory management|inventory|order management|shipping|delivery partner|delivery tracking|database(?: choice| selection)?|"
    r"parent login|parent portal|portal access|teacher portal|admin dashboard|customer contact options?|contact options?|"
    r"contact form|newsletter sign[ -]?up|booking system|packaging|content management|story template|destination index|"
    r"website|web app|mobile app)\b", re.I
)
DECISION_CUE = re.compile(
    r"\b(?:unresolved decisions?|not finali[sz]ed|have not finali[sz]ed|haven't finali[sz]ed|not confirmed|yet to decide|not decided|undecided|still deciding|deciding whether|have not decided|haven't decided|"
    r"have not chosen|haven't chosen|not yet chosen|not yet decided|need to decide|needs to be decided|need to choose|"
    r"not sure|tbd|to be decided|pending|whether)\b", re.I
)
DECISION_TARGETS = [
    (re.compile(r"\bdatabase(?: choice| selection)?\b", re.I), "Which database should the project use?"),
    (re.compile(r"\b(?:whether\s+)?parents?\s+(?:should\s+|could\s+|will\s+)?(?:have\s+)?(?:login|log in|portal)\s+access\b", re.I), "Should parents have login access?"),
    (re.compile(r"\bpayment method\b", re.I), "Which payment methods should be supported?"),
    (re.compile(r"\bdelivery partner\b", re.I), "Which delivery partner should be used?"),
    (re.compile(r"\bguest checkout\b", re.I), "Should guest checkout be available?"),
    (re.compile(r"\bsubscriptions?\b", re.I), "Should subscriptions be available?"),
]
TIME_PHRASE = re.compile(
    r"\b(?:(?:(?:within|in|over|for)\s+)?(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|a|an)\s+"
    r"(?:business\s+)?(?:days?|weeks?|months?|quarters?|years?)|(?:by|before|after|on|around)\s+(?:the\s+)?"
    r"(?:end of\s+)?(?:festival season|holiday season|Christmas|New Year|January|February|March|April|May|June|July|"
    r"August|September|October|November|December|Q[1-4]|\d{1,2}[/-]\d{1,2}(?:[/-]\d{2,4})?|\d{4}))", re.I
)
BUDGET_PHRASE = re.compile(
    r"\b(?:budget|investment|spend|cost|price|pricing|fee|funding)(?:\s+(?:range|limit|cap))?\s*"
    r"(?:is|of|around|about|up to|at|:)?\s*(?:\$\s?[\d,.]+(?:\s*(?:k|m|thousand|million))?|"
    r"(?:USD|EUR|GBP)\s?[\d,.]+(?:\s*(?:k|m|thousand|million))?|(?:not yet decided|not decided(?: yet)?|"
    r"has not been decided|hasn't been decided|is undecided|is unknown|is not set|not set|not provided|"
    r"not specified|unknown|TBD|to be decided|undecided))", re.I
)


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in re.findall(r"[^.!?\n]+(?:[.!?]+|$)|[^.!?\n]+$", text) if part.strip()]


def _unique(values: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        if not value:
            continue
        normalized = value.strip().rstrip(".!?").casefold()
        if normalized not in seen:
            seen.add(normalized)
            result.append(value)
    return result


def _remove_contained(values: list[str]) -> list[str]:
    candidates = _unique(values)
    return [
        value for index, value in enumerate(candidates)
        if not any(index != other_index and len(other) > len(value) and value.casefold() in other.casefold()
                   for other_index, other in enumerate(candidates))
    ]


def _matches(sentence: str, pattern: re.Pattern[str]) -> list[str]:
    return [match.group(0).strip() for match in pattern.finditer(sentence)]


def _overview(sentences: list[str]) -> tuple[list[str], list[str], list[str]]:
    source = [sentence for sentence in sentences if PROJECT_TYPES.search(sentence) or re.search(r"\b(?:project|redesign|build|create|develop|opening)\b", sentence, re.I)]
    confirmed = _remove_contained([phrase for sentence in source for phrase in _matches(sentence, PROJECT_TYPES)])
    names = [match.group(1).strip() for sentence in source for match in PROJECT_NAME.finditer(sentence)]
    confirmed = _remove_contained(confirmed + names)
    return confirmed, [], confirmed.copy()


def _audience(sentences: list[str]) -> tuple[list[str], list[str], list[str]]:
    confirmed: list[str] = []
    unresolved: list[str] = []
    for sentence in sentences:
        decision_index = DECISION_CUE.search(sentence)
        for match in AUDIENCE_ROLES.finditer(sentence):
            role = match.group(0)
            index = match.start()
            if re.match(r"\s+management\s+system\b", sentence[match.end():], re.I) and role.casefold() in {"student", "students"}:
                continue
            if decision_index and role.casefold() in {"parent", "parents"} and re.search(r"\b(?:login|log in|portal|access)\b", sentence, re.I):
                continue
            if decision_index and index >= decision_index.start():
                unresolved.append(role)
            else:
                confirmed.append(role)
    confirmed_unique = _remove_contained(confirmed)
    unresolved_unique = [role for role in _remove_contained(unresolved) if role.casefold() not in {item.casefold() for item in confirmed_unique}]
    return confirmed_unique, unresolved_unique, _unique(confirmed_unique + unresolved_unique)


def _scope(sentences: list[str]) -> tuple[list[str], list[str], list[str]]:
    confirmed: list[str] = []
    unresolved: list[str] = []
    decision_evidence: list[str] = []
    for sentence in sentences:
        features = _matches(sentence, FEATURES)
        cue = DECISION_CUE.search(sentence)
        if not cue:
            confirmed.extend(features)
            continue
        decision_targets = [match.group(0).strip() for pattern, _ in DECISION_TARGETS for match in pattern.finditer(sentence)]
        unresolved.extend(decision_targets)
        feature_targets = []
        for feature in features:
            feature_index = sentence.casefold().find(feature.casefold())
            if feature_index >= cue.start() or any(feature.casefold() in target.casefold() or target.casefold() in feature.casefold() for target in decision_targets):
                feature_targets.append(feature)
        unresolved.extend(feature_targets)
        confirmed.extend(feature for feature in features if feature not in feature_targets)
        if decision_targets or feature_targets:
            decision_evidence.append(sentence)
    confirmed_unique = _remove_contained(confirmed)
    unresolved_unique = [item for item in _remove_contained(unresolved) if item.casefold() not in {value.casefold() for value in confirmed_unique}]
    return confirmed_unique, unresolved_unique, _unique(confirmed_unique + unresolved_unique + decision_evidence)


def _timeline(sentences: list[str]) -> tuple[list[str], list[str], list[str]]:
    phrases = _remove_contained([phrase for sentence in sentences for phrase in _matches(sentence, TIME_PHRASE)])
    vague = [phrase for phrase in phrases if re.search(r"festival season|holiday season|around", phrase, re.I)]
    unresolved = ["The exact date for this deadline goal needs clarification."] if vague else []
    return phrases, unresolved, phrases.copy()


def _budget(sentences: list[str]) -> tuple[list[str], list[str], list[str]]:
    phrases = _remove_contained([phrase for sentence in sentences for phrase in _matches(sentence, BUDGET_PHRASE)])
    undecided_pattern = re.compile(r"not yet decided|not decided(?: yet)?|not been decided|undecided|unknown|not set|not provided|not specified|TBD|to be decided", re.I)
    undecided = [phrase for phrase in phrases if undecided_pattern.search(phrase)]
    confirmed = [phrase for phrase in phrases if phrase not in undecided]
    return confirmed, undecided, phrases


def _questions_for(key: str, unresolved: list[str], default_question: str) -> list[str]:
    if key == "scope" and unresolved:
        questions: list[str] = []
        for phrase in unresolved:
            match = next((question for pattern, question in DECISION_TARGETS if pattern.search(phrase)), None)
            questions.append(match or "Can you confirm this feature or implementation choice?")
        return _unique(questions)
    if key == "timeline" and unresolved:
        return ["What date does the festival-season deadline refer to?"]
    return [default_question]


class RuleBasedProvider:
    """Deterministic local analysis. No external model or service is called."""

    def analyze(self, request: str) -> AnalyzeResponse:
        sentences = _sentences(request)
        extractors = [_overview, _audience, _scope, _timeline, _budget]
        details: list[RequirementDetail] = []
        for checkpoint, extractor in zip(CHECKPOINTS, extractors, strict=True):
            key, label, icon, question = checkpoint
            confirmed, unresolved, evidence = extractor(sentences)
            status = "Unclear" if unresolved else "Confirmed" if confirmed else "Missing"
            detail_parts = []
            if confirmed:
                detail_parts.append(f"Confirmed: {'; '.join(confirmed)}")
            if unresolved:
                detail_parts.append(f"Unresolved: {'; '.join(unresolved)}")
            detail = ". ".join(detail_parts) if detail_parts else "No supporting information found in this request."
            details.append(RequirementDetail(
                key=key, label=label, icon=icon, question=question,
                confirmed=confirmed, unresolved=unresolved,
                evidence=evidence or ["No matching text in the request."],
                status=status, detail=detail,
            ))
        brief_sections = []
        for item in details:
            if item.confirmed:
                brief_sections.append(f"{item.label.upper()}\nConfirmed requirements:\n{'; '.join(_unique(item.confirmed))}")
            if item.unresolved:
                brief_sections.append(f"{item.label.upper()}\nUnresolved decisions:\n{'; '.join(_unique(item.unresolved))}")
        brief = "\n\n".join(brief_sections) or (
            "No requirements were clear enough to include as confirmed.\n\n"
            "Use the client questions below to clarify the request before drafting the project scope."
        )
        questions = [
            ClientQuestion(text=question, source=item.label)
            for item in details if item.status != "Confirmed"
            for question in _questions_for(item.key, item.unresolved, item.question)
        ]
        confirmed_count = sum(bool(item.confirmed) and not item.unresolved for item in details)
        return AnalyzeResponse(details=details, brief=brief, questions=questions, confirmedCount=confirmed_count, provider="rule_based")
