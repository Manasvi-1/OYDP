"""Process due notifications and deliver opted-in email previews to the local JSONL sink.

Use the migration/owner connection and run only against a database you operate.
The notification ID is the sink's deduplication key if a write survives a crash
before PostgreSQL commits the acknowledgement.
"""

import json
import os
from datetime import datetime, timezone

import psycopg
from psycopg.rows import dict_row


def deliver(dsn, sink, limit=100, tenant_id=None):
    if not 1 <= limit <= 5000:
        raise ValueError('Delivery batch must be between 1 and 5000')
    delivered = 0
    failure = None
    with psycopg.connect(dsn, row_factory=dict_row) as conn:
        rows = conn.execute(
            """SELECT n.id, n.tenant_id, n.recipient_subject
                 FROM public.ownership_action_notifications n
                WHERE (%(tenant)s::uuid IS NULL OR n.tenant_id = %(tenant)s)
                  AND n.status IN ('pending', 'deferred')
                  AND n.scheduled_for <= clock_timestamp()
                ORDER BY n.scheduled_for, n.id
                LIMIT %(limit)s
                FOR UPDATE SKIP LOCKED""",
            {'tenant': tenant_id, 'limit': limit},
        ).fetchall()
        for row in rows:
            conn.execute(
                "SELECT set_config('app.tenant_id', %s, true), set_config('app.subject_id', %s, true)",
                (str(row['tenant_id']), row['recipient_subject']),
            )
            note = conn.execute(
                'SELECT * FROM public.process_ownership_action_notification(%s, %s)',
                (row['tenant_id'], row['id']),
            ).fetchone()
            if note['channel'] == 'in_app' and note['status'] == 'delivered':
                delivered += 1
                continue
            if note['channel'] != 'email' or note['status'] != 'pending':
                continue

            delivered_at = datetime.now(timezone.utc)
            payload = {
                'notification_id': str(note['id']),
                'tenant_id': str(note['tenant_id']),
                'property_id': str(note['property_id']),
                'task_id': str(note['task_id']),
                'channel': note['channel'],
                'event_kind': note['event_kind'],
                'preview_text': note['preview_text'],
                'recipient_subject': note['recipient_subject'],
                'delivered_at': delivered_at.isoformat(),
            }
            try:
                with open(sink, 'a', encoding='utf-8') as handle:
                    handle.write(json.dumps(payload, ensure_ascii=True) + '\n')
                    handle.flush()
                    os.fsync(handle.fileno())
            except OSError as exc:
                conn.execute(
                    """UPDATE public.ownership_action_notifications
                       SET status = 'failed', attempt_count = attempt_count + 1,
                           last_attempt_at = clock_timestamp()
                       WHERE id = %s AND tenant_id = %s""",
                    (note['id'], note['tenant_id']),
                )
                failure = exc
                break
            conn.execute(
                """UPDATE public.ownership_action_notifications
                   SET status = 'delivered', attempt_count = attempt_count + 1,
                       last_attempt_at = %s, delivered_at = %s
                   WHERE id = %s AND tenant_id = %s""",
                (delivered_at, delivered_at, note['id'], note['tenant_id']),
            )
            delivered += 1
    if failure is not None:
        raise failure
    return delivered


if __name__ == '__main__':
    count = deliver(
        os.environ['MIGRATION_DATABASE_URL'],
        os.environ['NOTIFICATION_SINK_PATH'],
        int(os.environ.get('NOTIFICATION_DELIVER_LIMIT', '100')),
        os.environ.get('NOTIFICATION_TENANT_ID'),
    )
    print(f'delivered {count}')
