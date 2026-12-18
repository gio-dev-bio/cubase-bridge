"""Read-only projections for the Rack 0.5 protocol."""
from collections import OrderedDict
from functools import lru_cache
import re
import secrets
from threading import Lock
history_lock = Lock()

history = OrderedDict()
core = ('style', 'threshold', 'ratio', 'knee', 'range', 'attack', 'auto release',
        'release', 'hold', 'lookahead', 'dry gain', 'wet gain', 'auto gain', 'mix',
        'stereo link', 'oversampling', 'output gain')


@lru_cache(maxsize=2048)
def describe(identity, pid, name):
    """Cache only structural information. Live values are never reused."""
    band = re.fullmatch(r'Band (\d+) (.+)', name, re.I)
    if band:
        return int(band[1]), band[2].casefold()
    return None, name.casefold()


def project(key, rows, status, since, **info):
    with history_lock:
        return _project(key, rows, status, since, **info)


def _project(key, rows, status, since, **info):
    current = {row['id']: row for row in rows}
    if len(current) != len(rows):
        raise ValueError('Duplicate parameter IDs')
    old = history.get(since)
    result = dict(status=status, **info)
    if old and old[0] == key:
        result['parameters'] = [v for k, v in current.items() if old[1].get(k) != v]
        removed = [k for k in old[1] if k not in current]
        if removed:
            result['removed'] = removed
        if not result['parameters'] and not removed and old[2] == result['status'] and old[3] == info:
            history.move_to_end(since)
            return dict(status=status, unchanged=True, cursor=since)
    else:
        result['parameters'] = rows
        if since:
            result['reset'] = True
    cursor = secrets.token_hex(8)
    history[cursor] = (key, current, status, info)
    while len(history) > 64:
        history.popitem(last=False)
    result['cursor'] = cursor
    return result


def read(identity, slot, fetch, search='', offset=0, full=False, since=''):
    if offset < 0 or len(search) > 96:
        raise ValueError('Invalid offset or search length')
    if full:
        if since:
            raise ValueError('Use since with compact reads only')
        return fetch(search, offset)
    name = slot.get('name', '')
    key = (identity, name, search, offset)
    bypass = slot.get('bypass')
    if not search and bypass is not False:
        return project(key, [], 'bypassed' if bypass else 'unknown_bypass', since)
    if not search and offset:
        raise ValueError('Offset requires search or full=true')

    def page(term, start=0):
        data = fetch(term, start)
        rows = data['parameters']
        if data['matches'] > start + len(rows) and not search:
            raise ValueError('Incomplete profile. Use targeted search or full=true')
        return rows, data['matches']

    def slim(p):
        return {k: p[k] for k in ('id', 'name', 'value', 'text', 'unit') if p.get(k) != '' and k in p}

    def desc(p):
        return describe(identity, p['id'], p['name'])

    if search:
        rows, total = page(search, offset)
        return project(key, list(map(slim, rows)), 'search', since, matches=total, bypass=bypass)

    plugin = name.casefold().removeprefix('fabfilter ')
    if plugin == 'pro-q 4':
        def flags(term):
            rows, _ = page(' ' + term)
            values = {desc(p)[0]: p['value'] for p in rows if desc(p)[1] == term.casefold()}
            if set(values) != set(range(1, 25)) or any(v not in (0, 1) for v in values.values()):
                raise ValueError('Unrecognized Pro-Q band flags. Use search or full=true')
            return {i for i, v in values.items() if v}
        active = flags('Used')
        if active:
            # Individual checks avoid truncation when other Enabled switches exist.
            enabled = set()
            for i in sorted(active):
                flag = [p for p in page(f'Band {i} Enabled')[0] if desc(p) == (i, 'enabled')]
                if len(flag) != 1 or flag[0]['value'] not in (0, 1):
                    raise ValueError('Cannot confirm band state')
                if flag[0]['value']:
                    enabled.add(i)
            active = enabled
        output = []
        for i in sorted(active):
            band = [p for p in page(f'Band {i} ')[0] if desc(p)[0] == i]
            fields = {desc(p)[1]: p for p in band}
            if any(fields.get(k, {}).get('value') != 1 for k in ['used', 'enabled']):
                raise ValueError('Band changed during capture. Retry')
            summary = ['shape', 'frequency', 'gain', 'q', 'slope', 'stereo placement',
                       'stereo mode', 'channel mode', 'processing mode']
            for gate, prefix in [('dynamic enabled','dynamic '), ('spectral enabled','spectral ')]:
                if fields.get(gate, {}).get('value') == 1:
                    summary.extend(k for k in fields if k.startswith(prefix))
            for k in dict.fromkeys(summary):
                if k in fields:
                    output.append(slim(fields[k]))
        return project(key, output, 'active_bands', since, bands=sorted(active))
    if plugin in ('pro-c 2', 'pro-c 3'):
        # The Rack exposes no generic per-control activation flag.
        selected = {}
        for field in core:
            if field == 'release' and selected.get('auto release', {}).get('value') == 1:
                continue
            matches = [p for p in page(field.title())[0] if desc(p)[1] == field]
            if len(matches) == 1:
                selected[field] = matches[0]
        if not selected:
            return project(key, [], 'unknown_profile_use_search', since)
        return project(key, list(map(slim, selected.values())), 'compressor_core', since)
    return project(key, [], 'unknown_profile_use_search', since)


def audio(data):
    fields = ('id', 'bus', 'peak_max', 'median_rms', 'lufs_s', 'lufs_i', 'true_peak',
              'corr', 'sub_corr', 'dominant_hz', 'median_bands', 'checks', 'gaps')
    def rounded(x):
        if isinstance(x, list):
            return [rounded(v) for v in x]
        return round(x, 4) if isinstance(x, float) else x
    return dict(status=data['status'], bands_Hz=data['bands_Hz'], instances=[
        {k: rounded(p[k]) for k in fields if k in p and p[k] != []}
        for p in data['instances']])
