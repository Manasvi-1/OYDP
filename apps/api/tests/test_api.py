from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health():
    assert client.get("/healthz").json() == {"status": "ok"}

def test_property_create_fails_closed_without_oidc():
    r = client.post("/v1/properties", json={"label": "Test", "jurisdiction": "KA"})
    assert r.status_code == 503

def test_property_read_fails_closed_without_oidc():
    r = client.get("/v1/properties/00000000-0000-0000-0000-000000000001")
    assert r.status_code == 503


def test_evidence_graph_fails_closed_without_oidc():
    r = client.get("/v1/properties/00000000-0000-0000-0000-000000000001/evidence-graph")
    assert r.status_code == 503


def test_evidence_conflicts_fails_closed_without_oidc():
    r = client.get("/v1/properties/00000000-0000-0000-0000-000000000001/evidence-conflicts")
    assert r.status_code == 503


def test_evidence_conflict_dispositions_fail_closed_without_oidc():
    pid = "00000000-0000-0000-0000-000000000001"
    listed = client.get(f"/v1/properties/{pid}/evidence-conflict-dispositions")
    assert listed.status_code == 503
    created = client.post(
        f"/v1/properties/{pid}/evidence-conflict-dispositions",
        json={
            'signal_kind': 'identifier_conflict',
            'signal_id': pid,
            'outcome': 'noted',
            'reason': 'Must fail closed without OIDC',
        },
    )
    assert created.status_code == 503


def test_dedup_candidates_fail_closed_without_oidc():
    cid = "00000000-0000-0000-0000-000000000001"
    assert client.get('/v1/dedup-candidates').status_code == 503
    assert client.post('/v1/dedup-candidates/generate').status_code == 503
    assert client.get(f'/v1/dedup-candidates/{cid}').status_code == 503
    assert client.get(f'/v1/dedup-candidates/{cid}/reviews').status_code == 503
    created = client.post(
        f'/v1/dedup-candidates/{cid}/reviews',
        json={'outcome': 'keep_separate', 'reason': 'Must fail closed without OIDC'},
    )
    assert created.status_code == 503


def test_academy_routes_fail_closed_without_oidc():
    tid = "00000000-0000-0000-0000-000000000001"
    assert client.get('/v1/academy/editorial/tracks').status_code == 503
    assert client.get(f'/v1/academy/editorial/tracks/{tid}').status_code == 503
    assert client.post('/v1/academy/editorial/seed').status_code == 503
    assert client.post(
        f'/v1/academy/editorial/tracks/{tid}/withdraw',
        json={'reason': 'Must fail closed without OIDC'},
    ).status_code == 503


def test_property_candidates_and_correction_requests_fail_closed_without_oidc():
    pid = "00000000-0000-0000-0000-000000000001"
    rid = "00000000-0000-0000-0000-000000000002"
    assert client.get(
        '/v1/property-candidates',
        params={'scheme': 'survey', 'value': '12/3', 'jurisdiction': 'KA'},
    ).status_code == 503
    created = client.post(
        f'/v1/properties/{pid}/correction-requests',
        json={'label': 'Next', 'jurisdiction': 'KA', 'reason': 'Must fail closed without OIDC'},
    )
    assert created.status_code == 503
    assert client.get(f'/v1/properties/{pid}/correction-requests').status_code == 503
    decided = client.post(
        f'/v1/properties/{pid}/correction-requests/{rid}/decision',
        json={'outcome': 'reject', 'reason': 'Must fail closed without OIDC'},
    )
    assert decided.status_code == 503


def test_privacy_response_headers():
    response=client.get('/healthz')
    assert response.headers['cache-control']=='no-store'
    assert response.headers['x-content-type-options']=='nosniff'


def test_correction_contract_isolates_records_and_pages():
    spec = app.openapi()
    schemas = spec['components']['schemas']
    correction = schemas['CorrectionRecord']
    assert {'id', 'tenant_id', 'property_id', 'previous_label', 'previous_jurisdiction', 'label', 'jurisdiction', 'actor_subject', 'recorded_at'} <= set(correction['required'])
    assert correction['properties']['tenant_id']['format'] == 'uuid'
    assert correction['properties']['property_id']['format'] == 'uuid'
    writers = schemas['WriteGrantPage']
    assert writers['required'] == ['items', 'next_cursor']
    assert 'next_cursor' in writers['properties']
    parameters = spec['paths']['/v1/properties/{property_id}/writers']['get']['parameters']
    assert {'limit', 'cursor'} <= {item['name'] for item in parameters}
    patch = spec['paths']['/v1/properties/{property_id}']['patch']
    assert patch['requestBody']['content']['application/json']['schema']['$ref'] == '#/components/schemas/PropertyCorrection'
    body = schemas['PropertyCorrection']
    assert body['additionalProperties'] is False
    assert set(body['required']) == {'label', 'jurisdiction'}
    assert set(body['properties']) == {'label', 'jurisdiction'}


def _schema_values(schema):
    if 'enum' in schema:
        return set(schema['enum'])
    if 'const' in schema:
        return {schema['const']}
    if 'anyOf' in schema:
        return {item.get('const') for item in schema['anyOf']}
    return set()


def test_trusted_evidence_contract_does_not_grant_title():
    spec = app.openapi()
    assert spec['info']['version'] == '0.24.0'
    paths = spec['paths']
    for path in (
        '/v1/properties/{property_id}/identifiers',
        '/v1/properties/{property_id}/reviews',
        '/v1/properties/{property_id}/consents',
        '/v1/properties/{property_id}/exports',
        '/v1/properties/{property_id}/evidence-graph',
        '/v1/properties/{property_id}/evidence-conflicts',
        '/v1/properties/{property_id}/evidence-conflict-dispositions',
        '/v1/properties/{property_id}/documents',
        '/v1/properties/{property_id}/audit',
        '/v1/sources',
        '/v1/sources/{source_id}/withdrawal',
        '/v1/tenant/membership-revocations',
        '/v1/tenant/session-invalidations',
        '/v1/dedup-candidates',
        '/v1/dedup-candidates/generate',
        '/v1/dedup-candidates/{candidate_id}',
        '/v1/dedup-candidates/{candidate_id}/reviews',
        '/v1/property-candidates',
        '/v1/properties/{property_id}/correction-requests',
        '/v1/properties/{property_id}/correction-requests/{request_id}/decision',
    ):
        assert path in paths
    schemas = spec['components']['schemas']
    packet = schemas['EvidencePacket']
    assert packet['properties']['title_verified']['const'] is False
    assert 'not a title certificate' in packet['properties']['notice']['const']
    assert 'sources' in packet['properties']
    assert packet['properties']['sources']['items']['$ref'].endswith('/SourceRecord')
    graph = schemas['EvidenceGraph']
    assert graph['properties']['title_verified']['const'] is False
    assert 'Evidence graph projection only' in graph['properties']['notice']['const']
    assert graph.get('additionalProperties') is not True
    edge = schemas['EvidenceGraphEdge']
    assert set(edge['required']) == {'from_kind', 'from_id', 'to_kind', 'to_id', 'relation'}
    assert 'get' in paths['/v1/properties/{property_id}/evidence-graph']
    assert 'post' not in paths['/v1/properties/{property_id}/evidence-graph']
    assert 'put' not in paths['/v1/properties/{property_id}/evidence-graph']
    assert 'delete' not in paths['/v1/properties/{property_id}/evidence-graph']
    conflicts = schemas['EvidenceConflicts']
    assert conflicts['properties']['title_verified']['const'] is False
    assert 'Unresolved evidence signals only' in conflicts['properties']['notice']['const']
    assert 'get' in paths['/v1/properties/{property_id}/evidence-conflicts']
    assert 'post' not in paths['/v1/properties/{property_id}/evidence-conflicts']
    assert set(conflicts['required']) >= {
        'property_id', 'title_verified', 'notice', 'unresolved',
        'open_unverified_claim_count', 'multiple_open_unverified_claims',
        'identifier_conflicts', 'claims_citing_withdrawn_sources',
        'documents_citing_withdrawn_sources', 'reviews_citing_withdrawn_sources',
        'dispositions', 'evidence_states',
    }
    assert 'evidence_state_notice' in conflicts['properties']
    assert 'evidence_states' in conflicts['properties']
    evidence_state = schemas['EvidenceState']
    assert 'open_correction_request' in _schema_values(evidence_state['properties']['code'])
    identifier = schemas['IdentifierRecord']
    assert 'jurisdiction_tag' in identifier['properties']
    disposition_create = schemas['EvidenceConflictDispositionCreate']
    assert disposition_create['additionalProperties'] is False
    assert set(disposition_create['required']) == {'signal_kind', 'signal_id', 'outcome', 'reason'}
    assert _schema_values(disposition_create['properties']['outcome']) == {'noted', 'kept_unresolved'}
    assert 'verified' not in _schema_values(disposition_create['properties']['outcome'])
    assert 'title' not in _schema_values(disposition_create['properties']['outcome'])
    disposition = schemas['EvidenceConflictDispositionRecord']
    assert disposition['properties']['title_effect']['const'] == 'none'
    assert disposition['properties']['verification_unchanged']['const'] is True
    assert 'Not a title certificate' in disposition['properties']['notice']['const']
    assert 'post' in paths['/v1/properties/{property_id}/evidence-conflict-dispositions']
    assert 'get' in paths['/v1/properties/{property_id}/evidence-conflict-dispositions']
    assert 'conflict.disposition_recorded' in _schema_values(schemas['AuditRecord']['properties']['event_type'])
    dedup_create = schemas['DedupReviewCreate']
    assert dedup_create['additionalProperties'] is False
    assert set(dedup_create['required']) == {'outcome', 'reason'}
    assert _schema_values(dedup_create['properties']['outcome']) == {
        'keep_separate', 'flag_possible_duplicate', 'needs_more_evidence',
    }
    assert 'merge' not in _schema_values(dedup_create['properties']['outcome'])
    assert 'verified' not in _schema_values(dedup_create['properties']['outcome'])
    dedup_review = schemas['DedupReviewRecord']
    assert dedup_review['properties']['title_effect']['const'] == 'none'
    assert dedup_review['properties']['properties_merged']['const'] is False
    assert dedup_review['properties']['verification_unchanged']['const'] is True
    assert 'does not merge properties' in dedup_review['properties']['notice']['const'].lower()
    dedup_comparison = schemas['DedupComparison']
    assert dedup_comparison['properties']['title_verified']['const'] is False
    assert dedup_comparison['properties']['properties_merged']['const'] is False
    assert 'post' in paths['/v1/dedup-candidates/generate']
    assert 'get' in paths['/v1/dedup-candidates']
    assert 'get' in paths['/v1/dedup-candidates/{candidate_id}']
    assert 'post' in paths['/v1/dedup-candidates/{candidate_id}/reviews']
    assert 'dedup.candidate_recorded' in _schema_values(schemas['AuditRecord']['properties']['event_type'])
    assert 'dedup.review_recorded' in _schema_values(schemas['AuditRecord']['properties']['event_type'])
    candidate_hit = schemas['PropertyCandidateHit']
    assert candidate_hit['properties']['title_verified']['const'] is False
    assert 'jurisdiction_tag' in candidate_hit['properties']
    candidate_page = schemas['PropertyCandidatePage']
    assert candidate_page['properties']['automatic_geo_scope']['const'] == 'blocked_pending_bb06'
    assert candidate_page['properties']['geographic_scope']['const'] == 'caller_supplied'
    correction_create = schemas['CorrectionRequestCreate']
    assert correction_create['additionalProperties'] is False
    assert set(correction_create['required']) == {'label', 'jurisdiction', 'reason'}
    correction_record = schemas['CorrectionRequestRecord']
    assert 'not title verification' in correction_record['properties']['notice']['const'].lower()
    decision_create = schemas['CorrectionDecisionCreate']
    assert _schema_values(decision_create['properties']['outcome']) == {'approve', 'reject'}
    assert 'get' in paths['/v1/property-candidates']
    assert 'post' in paths['/v1/properties/{property_id}/correction-requests']
    assert 'get' in paths['/v1/properties/{property_id}/correction-requests']
    assert 'post' in paths['/v1/properties/{property_id}/correction-requests/{request_id}/decision']
    graph_edge = schemas['EvidenceGraphEdge']
    assert 'correction_request' in _schema_values(graph_edge['properties']['from_kind'])
    assert 'requests_correction' in _schema_values(graph_edge['properties']['relation'])
    assert 'applies_correction' in _schema_values(graph_edge['properties']['relation'])
    assert 'correction.requested' in _schema_values(schemas['AuditRecord']['properties']['event_type'])
    assert 'correction.approved' in _schema_values(schemas['AuditRecord']['properties']['event_type'])
    assert 'correction.rejected' in _schema_values(schemas['AuditRecord']['properties']['event_type'])
    assert schemas['ReviewRecord']['properties']['title_effect']['const'] == 'none'
    assert 'claim_id' in schemas['ReviewCreate']['properties']
    assert 'claim_id' in schemas['ReviewRecord']['properties']
    assert 'document_id' in schemas['ReviewCreate']['properties']
    assert 'document_id' in schemas['ReviewRecord']['properties']
    assert 'identifier_id' in schemas['ReviewCreate']['properties']
    assert 'identifier_id' in schemas['ReviewRecord']['properties']
    assert schemas['ReviewRecord']['properties']['title_effect']['const'] == 'none'
    assert schemas['SourceRecord']['properties']['rights_status']['const'] == 'unknown'
    assert 'rights_status' not in schemas['SourceCreate']['properties']
    assert schemas['SourceCreate']['additionalProperties'] is False
    claim_create = schemas['ClaimCreate']
    assert set(claim_create['required']) == {'statement'}
    assert 'source_id' in claim_create['properties']
    assert claim_create['additionalProperties'] is False
    claim_record = schemas['ClaimRecord']
    assert claim_record['properties']['kind']['const'] == 'user_claim'
    assert claim_record['properties']['verification_status']['const'] == 'unverified'
    assert 'source_id' in claim_record['properties']
    assert 'source_id' in schemas['PacketClaim']['properties']
    assert '/v1/properties/{property_id}/documents/{document_id}/attribution' in paths
    doc = schemas['DocumentRecord']['properties']
    assert 'claim_id' in doc and 'source_id' in doc and 'identifier_id' in doc
    attribution = schemas['DocumentAttribution']
    assert attribution['additionalProperties'] is False
    assert set(attribution['properties']) == {'claim_id', 'source_id', 'identifier_id'}
    packet_docs = schemas['EvidencePacket']['properties']['documents']
    assert packet_docs['items']['$ref'] == '#/components/schemas/DocumentRecord'
    assert _schema_values(schemas['IdentifierCreate']['properties']['scheme']) == {'internal', 'survey', 'municipal', 'khata'}
    assert _schema_values(schemas['ReviewCreate']['properties']['disposition']) == {'recorded', 'abstained'}
    assert _schema_values(schemas['ConsentCreate']['properties']['purpose']) == {
        'passport_export', 'case_history_export',
    }
    audit = schemas['AuditRecord']['properties']
    assert set(audit) == {'event_type', 'actor_subject', 'recorded_at', 'delivered_at'}
    assert 'document.attributed' in _schema_values(schemas['AuditRecord']['properties']['event_type'])
    assert 'case.opened' in _schema_values(schemas['AuditRecord']['properties']['event_type'])
    assert '/v1/properties/{property_id}/transaction-cases' in paths


def test_advisor_contract_is_procedural_only():
    spec = app.openapi()
    paths = spec['paths']
    for path in (
        '/v1/advisor/rules',
        '/v1/advisor/rules/approved',
        '/v1/advisor/ask',
        '/v1/advisor/history',
        '/v1/advisor/eval-cases',
        '/v1/advisor/evaluate',
        '/v1/advisor/rollout-gates',
        '/v1/advisor/rollout/expand',
    ):
        assert path in paths
    schemas = spec['components']['schemas']
    answer = schemas['AdvisorAnswerRecord']
    assert answer['properties']['legal_advice']['const'] is False
    assert answer['properties']['title_opinion']['const'] is False
    assert answer['properties']['human_finish_required']['const'] is True
    assert 'authorized human' in answer['properties']['notice']['const'].lower()
    rule = schemas['AdvisorRuleRecord']
    assert rule['properties']['legal_advice']['const'] is False
    assert rule['properties']['title_opinion']['const'] is False
