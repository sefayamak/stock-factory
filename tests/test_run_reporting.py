import csv
import json
import random

from PIL import Image

from stock_factory import config, pipeline


def test_local_ingestion_reports_distinct_production_stages(tmp_path, monkeypatch, capsys):
    for name, path in {'INBOX_DIR': 'inbox', 'OUT_DIR': 'output', 'STATE_DIR': 'state',
                       'TREND_SNAPSHOT_DIR': 'trends'}.items():
        monkeypatch.setattr(config, name, tmp_path / path)
    monkeypatch.setattr(config, 'DAILY_TARGET_MIN', 1)
    monkeypatch.setattr(config, 'ENABLED_ADAPTERS', ['manual_inbox'])
    monkeypatch.setattr(config, 'ADOBE_MARKETPLACE_ACTIVE', False)
    for key in ('GOOGLE_OAUTH_CLIENT_ID', 'GOOGLE_OAUTH_CLIENT_SECRET',
                'GOOGLE_OAUTH_REFRESH_TOKEN', 'GOOGLE_SERVICE_ACCOUNT_JSON',
                'DRIVE_ADOBE_FOLDER_ID', 'DRIVE_MAGNIFIC_FOLDER_ID'):
        monkeypatch.setattr(config, key, '')

    pipeline.run('2026-12-03', target=3, dry_run=True)
    report = capsys.readouterr().out
    assert 'Planning only' in report and 'ALERT:' not in report

    config.INBOX_DIR.mkdir()
    img = Image.frombytes('L', (2048, 2048), random.Random(77).randbytes(2048 ** 2))
    img.save(config.INBOX_DIR / 'a.png')
    img.save(config.INBOX_DIR / 'b.png')
    Image.new('RGB', (32, 32)).save(config.INBOX_DIR / 'c.png')
    summary = pipeline.run('2026-12-04', target=3, dry_run=False)
    assert summary['counts'] == {'fetched': 3, 'qc_passed': 1, 'qc_rejected': 1,
                                 'duplicate_rejected': 1, 'archived': 0, 'archive_skipped': 1}
    saved = json.loads((config.STATE_DIR / 'run-2026-12-04.json').read_text())
    assert saved['run']['local_pending_human_qc'] == {'adobe': 0, 'magnific': 1}
    assert saved['run']['marketplace_submitted'] == 0
    with (config.OUT_DIR / 'submission.csv').open() as f:
        accepted = [row for row in csv.DictReader(f) if row['status'] == 'PENDING_HUMAN_VISUAL_QC']
    assert len(accepted) == 1
    assert accepted[0]['drive_status'] == 'drive_not_configured'
    assert 'adobe (paused)' in capsys.readouterr().out

    pipeline.run('2026-12-05', target=3, dry_run=False)
    report = capsys.readouterr().out
    assert 'No source images ingested' in report and 'ALERT:' in report
