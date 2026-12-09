"""Each source gets three tries; when all fail, its last good copy for the area stands in (D19).

A source that answers is saved under cache/last/<area>/ (the workflow keeps that folder between runs).
When it fails three times the saved copy is put back in inputs/ and its snapshot says how old it is,
so the rest of the area still publishes. Past MAX_AGE_DAYS the old copy is not used and the source
counts as failed, which holds the area back as before.
"""
import datetime
import json
import shutil
import time
import traceback
from pathlib import Path

TRIES = 3
WAITS = (60, 180)          # seconds before the second and third tries
MAX_AGE_DAYS = 35          # five weekly runs
EXTRA = {'atp': ('atp-hosts.json',)}


def files(name):
    return (f'{name}.parquet', *EXTRA.get(name, ()))


def fetch(name, fn, inputs, last, today, sleep=time.sleep):
    """Run fn() up to TRIES times. Returns its snapshot, the last good one marked with `fallback`,
    or dict(error=...) when there is nothing usable."""
    inputs, last = Path(inputs), Path(last)
    error = ''
    for i in range(TRIES):
        try:
            snap = fn()
            keep(name, snap, inputs, last, today)
            return snap
        except Exception as e:
            traceback.print_exc()
            error = f'{type(e).__name__}: {e}'
            print(f'{name}: try {i + 1} of {TRIES} failed: {error[:200]}', flush=True)
            if i < TRIES - 1:
                sleep(WAITS[i])
    old = restore(name, inputs, last, today)
    if old is None:
        return dict(source=name, error=error)
    age = old['fallback']['age_days']
    if age > MAX_AGE_DAYS:
        return dict(source=name, error=f'{error} (last good copy is {age} days old, past {MAX_AGE_DAYS})')
    old['fallback']['error'] = error
    print(f'{name}: using the copy from {old["fallback"]["fetched"]} ({age} days old)', flush=True)
    return old


def keep(name, snap, inputs, last, today):
    """Save what a source just fetched as its last good copy."""
    if not all((inputs / f).exists() for f in files(name)[:1]):
        return
    last.mkdir(parents=True, exist_ok=True)
    for f in files(name):
        if (inputs / f).exists():
            shutil.copy(inputs / f, last / f)
    (last / f'{name}.json').write_text(json.dumps(dict(snapshot=snap, fetched=today.isoformat()), ensure_ascii=False))


def restore(name, inputs, last, today):
    """Put the last good copy back into inputs; its snapshot with `fallback`, or None."""
    meta = last / f'{name}.json'
    if not meta.exists() or not all((last / f).exists() for f in files(name)[:1]):
        return None
    m = json.loads(meta.read_text())
    inputs.mkdir(parents=True, exist_ok=True)
    for f in files(name):
        if (last / f).exists():
            shutil.copy(last / f, inputs / f)
    fetched = datetime.date.fromisoformat(m['fetched'])
    snap = {k: v for k, v in m['snapshot'].items() if k != 'fallback'}
    snap['fallback'] = dict(fetched=m['fetched'], age_days=(today - fetched).days)
    return snap


def stale(snaps):
    """Sources standing in with an older copy: ['fsa (12 days old: HTTPError ...)']."""
    return [f"{n} ({s['fallback']['age_days']} days old: {s['fallback'].get('error', '')[:120]})"
            for n, s in snaps.items() if 'fallback' in s and 'error' not in s]
