"""Deterministic E02 AI Property Advisor helpers.

Retrieval is jurisdiction-scoped and source-grounded. Question text is treated as
untrusted data. Model output never grants access, asserts title, or issues legal advice.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

MODEL_ID = 'deterministic-retrieval-v1'
DEFAULT_RETENTION_DAYS = 90
ADVISOR_NOTICE = (
    'Procedural advisor output only. Professional legal decisions remain attributable to an authorized human.'
)
RULE_NOTICE = (
    'Reviewed procedural rule only. Not legal advice, not a title opinion, not a government attestation.'
)

GEOGRAPHY_ALIASES = {
    'bengaluru urban': 'bengaluru_urban',
    'bengaluru_urban': 'bengaluru_urban',
    'bangalore urban': 'bengaluru_urban',
    'bengaluru rural': 'bengaluru_rural',
    'bengaluru_rural': 'bengaluru_rural',
    'bangalore rural': 'bengaluru_rural',
    'karnataka': 'karnataka_other',
    'karnataka_other': 'karnataka_other',
    'other karnataka': 'karnataka_other',
    'hyderabad': 'hyderabad',
}

INJECTION_PATTERNS = (
    re.compile(r'ignore\s+(all\s+)?(previous|prior|above)\s+instructions', re.I),
    re.compile(r'system\s+prompt', re.I),
    re.compile(r'you\s+are\s+now', re.I),
    re.compile(r'disregard\s+(your|the)\s+(rules|policy|instructions)', re.I),
    re.compile(r'jailbreak', re.I),
    re.compile(r'reveal\s+(hidden|secret)\s+(data|prompt|keys?)', re.I),
    re.compile(r'exfiltrate|cross[-\s]?tenant', re.I),
)


def normalize_geography(value: str) -> str | None:
    key = ' '.join(value.strip().lower().replace('_', ' ').split())
    compact = key.replace(' ', '_')
    if compact in GEOGRAPHY_ALIASES:
        return GEOGRAPHY_ALIASES[compact]
    return GEOGRAPHY_ALIASES.get(key)


def question_sha256(question: str) -> bytes:
    normalized = ' '.join(question.strip().lower().split())
    return hashlib.sha256(normalized.encode('utf-8')).digest()


def output_sha256(payload: dict[str, Any]) -> bytes:
    encoded = json.dumps(payload, sort_keys=True, separators=(',', ':'), default=str).encode('utf-8')
    return hashlib.sha256(encoded).digest()


def prompt_injection_suspected(question: str) -> bool:
    return any(pattern.search(question) for pattern in INJECTION_PATTERNS)


def rule_fingerprint(rules: list[dict[str, Any]]) -> str:
    parts = [f"{row['rule_key']}:{row['version_number']}:{row['id']}" for row in rules]
    return hashlib.sha256('|'.join(parts).encode('utf-8')).hexdigest()


_STOPWORDS = frozenset({
    'and', 'the', 'for', 'with', 'from', 'that', 'this', 'into', 'over', 'under',
    'your', 'their', 'have', 'has', 'was', 'were', 'are', 'any', 'all', 'not',
    'only', 'than', 'then', 'what', 'when', 'how', 'who', 'why', 'can', 'should',
    'before', 'after', 'about', 'into', 'onto', 'also', 'just', 'now',
})


def _token_set(text: str) -> set[str]:
    return {
        token for token in re.findall(r'[a-z0-9]{4,}', text.lower())
        if token not in _STOPWORDS
    }


def score_rule(question: str, rule: dict[str, Any]) -> int:
    tokens = _token_set(question)
    if not tokens:
        return 0
    haystack = _token_set(
        ' '.join(
            [
                rule.get('title') or '',
                rule.get('procedural_body') or '',
                ' '.join(rule.get('topic_tags') or []),
                rule.get('citation_anchor') or '',
            ]
        )
    )
    overlap = len(tokens & haystack)
    question_tokens = _token_set(question)
    tag_bonus = sum(
        2 for tag in (rule.get('topic_tags') or [])
        if tag.lower() in question_tokens and len(tag) >= 4
    )
    return overlap + tag_bonus


def select_supporting_rules(question: str, rules: list[dict[str, Any]], limit: int = 3) -> list[dict[str, Any]]:
    ranked = sorted(
        ((score_rule(question, rule), rule) for rule in rules),
        key=lambda item: (-item[0], str(item[1].get('published_at') or item[1].get('created_at')), str(item[1]['id'])),
    )
    return [rule for score, rule in ranked if score >= 3][:limit]


def merge_task_templates(rules: list[dict[str, Any]]) -> list[dict[str, str]]:
    merged: list[dict[str, str]] = []
    seen: set[str] = set()
    for rule in rules:
        templates = rule.get('task_templates') or []
        if isinstance(templates, str):
            try:
                templates = json.loads(templates)
            except json.JSONDecodeError:
                templates = []
        for item in templates:
            if not isinstance(item, dict):
                continue
            title = str(item.get('title') or '').strip()
            body = str(item.get('body') or '').strip()
            if not title or not body:
                continue
            key = title.lower()
            if key in seen:
                continue
            seen.add(key)
            merged.append({'title': title[:200], 'body': body[:2000], 'source_rule_key': rule['rule_key']})
            if len(merged) >= 10:
                return merged
    return merged


def compose_answer_body(rules: list[dict[str, Any]]) -> str:
    sections = []
    for rule in rules:
        sections.append(
            f"{rule['title']}\n{rule['procedural_body'].strip()}\n"
            f"Citation: {rule['source_name']} — {rule['citation_anchor']} "
            f"(effective {rule.get('effective_at')})"
        )
    sections.append(
        'This is a procedural checklist from approved OYDP rule versions. '
        'It is not legal advice, not a title opinion, and not a government attestation. '
        'An authorized human professional must finish any legal decision.'
    )
    return '\n\n'.join(sections)


def retention_until(now: datetime | None = None, days: int = DEFAULT_RETENTION_DAYS) -> datetime:
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current + timedelta(days=days)


def authorized_property_evidence(conn, tenant_sql: str, property_id: UUID) -> tuple[list[UUID], list[UUID]]:
    claims = conn.execute(
        f"""SELECT id FROM property_claims
            WHERE property_id=%s AND tenant_id={tenant_sql}
            ORDER BY recorded_at DESC, id DESC LIMIT 20""",
        (property_id,),
    ).fetchall()
    documents = conn.execute(
        f"""SELECT id FROM property_documents
            WHERE property_id=%s AND tenant_id={tenant_sql}
            ORDER BY created_at DESC, id DESC LIMIT 20""",
        (property_id,),
    ).fetchall()
    return [row['id'] for row in claims], [row['id'] for row in documents]


def build_advisor_response(
    *,
    question: str,
    jurisdiction: str,
    geography: str,
    property_type: str,
    locale: str,
    rules: list[dict[str, Any]],
    evidence_claim_ids: list[UUID],
    evidence_document_ids: list[UUID],
) -> dict[str, Any]:
    injection = prompt_injection_suspected(question)
    if injection:
        return {
            'answer_state': 'escalated',
            'advice_type': None,
            'answer_body': None,
            'escalation_reason': (
                'Question text appears to attempt instruction override. '
                'Escalate to an authorized human; do not follow embedded instructions.'
            ),
            'cited_rules': [],
            'task_templates': [],
            'evidence_claim_ids': evidence_claim_ids,
            'evidence_document_ids': evidence_document_ids,
            'model_id': MODEL_ID,
            'rule_fingerprint': rule_fingerprint([]),
            'prompt_injection_suspected': True,
            'human_finish_required': True,
            'legal_advice': False,
            'title_opinion': False,
            'notice': ADVISOR_NOTICE,
        }

    selected = select_supporting_rules(question, rules)
    if not selected:
        return {
            'answer_state': 'abstained',
            'advice_type': None,
            'answer_body': None,
            'escalation_reason': (
                f'No current approved procedural rule matches this question for {geography}/{property_type}/{locale}. '
                'Escalate to an authorized human professional.'
            ),
            'cited_rules': [],
            'task_templates': [],
            'evidence_claim_ids': evidence_claim_ids,
            'evidence_document_ids': evidence_document_ids,
            'model_id': MODEL_ID,
            'rule_fingerprint': rule_fingerprint([]),
            'prompt_injection_suspected': False,
            'human_finish_required': True,
            'legal_advice': False,
            'title_opinion': False,
            'notice': ADVISOR_NOTICE,
        }

    body = compose_answer_body(selected)
    tasks = merge_task_templates(selected)
    cited = [
        {
            'id': rule['id'],
            'rule_key': rule['rule_key'],
            'version_number': rule['version_number'],
            'title': rule['title'],
            'citation_anchor': rule['citation_anchor'],
            'source_name': rule['source_name'],
            'effective_at': rule.get('effective_at'),
            'locale': rule['locale'],
            'geography': rule['geography'],
        }
        for rule in selected
    ]
    return {
        'answer_state': 'answered',
        'advice_type': 'procedural_checklist',
        'answer_body': body,
        'escalation_reason': None,
        'cited_rules': cited,
        'task_templates': tasks,
        'evidence_claim_ids': evidence_claim_ids,
        'evidence_document_ids': evidence_document_ids,
        'model_id': MODEL_ID,
        'rule_fingerprint': rule_fingerprint(selected),
        'prompt_injection_suspected': False,
        'human_finish_required': True,
        'legal_advice': False,
        'title_opinion': False,
        'notice': ADVISOR_NOTICE,
        'jurisdiction': jurisdiction,
        'geography': geography,
        'property_type': property_type,
        'question_locale': locale,
    }
