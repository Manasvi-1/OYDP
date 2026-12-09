"""Deliver due ownership-action notifications to a local JSONL sink.

Uses the migration/owner connection. The sink receives preview_text and
delivery identifiers only — never task title, body, property label, or
evidence. Run only against a database you operate.
"""
import json
import os

import psycopg
from psycopg.rows import dict_row


def deliver(dsn, sink, limit=100, tenant_id=None, subject_id='delivery-worker'):
    if limit < 1 or limit > 5000:
        raise ValueError('Delivery batch must be between 1 and 5000')
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        if tenant_id is None:
            row = conn.execute(
                """SELECT tenant_id FROM public.ownership_action_notifications
                   WHERE status IN ('pending', 'deferred') AND scheduled_for <= clock_timestamp()
                   ORDER BY scheduled_for, id LIMIT 1"""
            ).fetchone()
            if row is None:
                return 0
            tenant_id = row['tenant_id']
        owner = conn.execute(
            """SELECT subject_id FROM public.tenant_memberships
                WHERE tenant_id = %s AND role = 'owner'
                ORDER BY subject_id LIMIT 1""",
            (tenant_id,),
        ).fetchone()
        worker = subject_id if subject_id != 'delivery-worker' else (owner['subject_id'] if owner else subject_id)
        conn.execute("SELECT set_config('app.tenant_id', %s, true)", (str(tenant_id),))
        conn.execute("SELECT set_config('app.subject_id', %s, true)", (worker,))
        rows = conn.execute(
            """SELECT id, tenant_id, property_id, task_id, channel, event_kind, preview_text,
                      recipient_subject, scheduled_for
                 FROM public.ownership_action_notifications
                WHERE tenant_id = %s
                  AND status IN ('pending', 'deferred')
                  AND scheduled_for <= clock_timestamp()
                ORDER BY scheduled_for, id
                LIMIT %s
                FOR UPDATE SKIP LOCKED""",
            (tenant_id, limit),
        ).fetchall()
        delivered = 0
        with open(sink, 'a', encoding='utf-8') as handle:
            for row in rows:
                result = conn.execute(
                    "SELECT * FROM public.process_ownership_action_notification(%s, %s)",
                    (tenant_id, row['id']),
                ).fetchone()
                if result is None:
                    continue
                if result['status'] == 'delivered':
                    handle.write(json.dumps({
                        'notification_id': str(result['id']),
                        'tenant_id': str(result['tenant_id']),
                        'property_id': str(result['property_id']),
                        'task_id': str(result['task_id']),
                        'channel': result['channel'],
                        'event_kind': result['event_kind'],
                        'preview_text': result['preview_text'],
                        'recipient_subject': result['recipient_subject'],
                        'delivered_at': result['delivered_at'].isoformat() if result['delivered_at'] else None,
                    }, ensure_ascii=True) + '\n')
                    delivered += 1
        return delivered


if __name__ == '__main__':
    count = deliver(
        os.environ['MIGRATION_DATABASE_URL'],
        os.environ['NOTIFICATION_SINK_PATH'],
        int(os.environ.get('NOTIFICATION_DELIVER_LIMIT', '100')),
        os.environ.get('NOTIFICATION_TENANT_ID'),
        os.environ.get('NOTIFICATION_SUBJECT_ID', 'delivery-worker'),
    )
    print(f'delivered {count}')
