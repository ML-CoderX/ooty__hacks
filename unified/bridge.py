"""Copy completed survey media into Discovery through its validated import."""
import csv
import asyncio
import io
import json
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import HTTPException, UploadFile
from sprint.discovery import api
from analysis_core import digest


async def attach(key, home, request):
    api.same_origin(request)
    if not key or any(c not in '0123456789abcdef' for c in key) or len(key) != 32:
        raise HTTPException(422, 'Choose an imported survey.')
    folder = home / key
    result = folder / 'result.json'
    if not result.is_file() or result.is_symlink() or folder.is_symlink():
        raise HTTPException(404, 'Survey not found.')
    data = json.loads(result.read_text(encoding='utf8'))
    if data.get('state') != 'ready' or data.get('simulated') or data.get('featureOnly'):
        raise HTTPException(409, 'Only completed media surveys can be attached.')
    for _ in range(240):
        if api.ready():
            break
        await asyncio.sleep(.5)
    else:
        raise HTTPException(409, 'Discovery is still building. Try again when it is ready.')
    if api._data is None:
        raise HTTPException(503, 'Discovery could not prepare its survey.')
    existing = {}
    names = set()
    for row in api._data[0]:
        existing.setdefault(row['key'], row)
        names.add(row['name'].lower())
    grouped = {}
    for row in data.get('rows', []):
        if row.get('kind') in ('audio', 'image'):
            grouped.setdefault(row['key'], []).append(row)
    files = []
    total = 0
    if len(grouped) > 31:
        raise HTTPException(422, 'Attach at most 31 media files per survey.')
    metadata = io.StringIO(newline='')
    writer = csv.writer(metadata)
    writer.writerow(['Filename', 'Site', 'Timestamp'])
    for checksum, rows in grouped.items():
        path = Path(data['sources'][checksum])
        if (path.is_symlink() or not path.is_file() or path.resolve().parent != folder.resolve()
                or digest(path) != checksum):
            raise HTTPException(409, 'Survey media is missing or changed.')
        size = path.stat().st_size
        total += size
        if size > 32 * 1024 * 1024 or total > 63 * 1024 * 1024:
            raise HTTPException(422, 'Survey exceeds Discovery import limits.')
        row = min(rows, key=lambda r: r.get('start', 0))
        name = row['name']
        if Path(name).name != name or chr(92) in name:
            raise HTTPException(422, 'Invalid source filename.')
        stamp = row.get('time', '')
        try:
            stamp = (datetime.fromisoformat(stamp) - timedelta(seconds=row.get('start', 0))).isoformat()
        except (ValueError, TypeError):
            stamp = ''
        previous = existing.get(checksum)
        if previous:
            previous_stamp = previous.get('time', '')
            try:
                previous_stamp = (datetime.fromisoformat(previous_stamp) -
                                  timedelta(seconds=previous.get('start', 0))).isoformat()
            except (ValueError, TypeError):
                previous_stamp = ''
            def same_time(a, b):
                try:
                    return datetime.fromisoformat(a) == datetime.fromisoformat(b)
                except (ValueError, TypeError):
                    return a == b
            if ((row.get('site') and row.get('site') != previous.get('site'))
                    or (stamp and not same_time(stamp, previous_stamp))):
                raise HTTPException(409, 'Duplicate media has conflicting site or time metadata.')
            continue
        if name.lower() in names:
            original_name = Path(name)
            name = f'{key[:12]}-{checksum[:12]}-{original_name.stem[:150]}{original_name.suffix}'
            if name.lower() in names:
                raise HTTPException(409, 'Cannot assign a unique Discovery filename.')
        names.add(name.lower())
        writer.writerow([name, row.get('site', ''), stamp])
        files.append(UploadFile(filename=name, file=io.BytesIO(path.read_bytes())))
    if not files:
        if grouped:
            return {'state': 'ready'}
        raise HTTPException(422, 'Survey has no media.')
    files.append(UploadFile(filename=f'survey-{key}.csv', file=io.BytesIO(metadata.getvalue().encode())))
    try:
        return await api.import_files(request=request, files=files)
    finally:
        for file in files:
            await file.close()
