"""Local unified Shola workspace."""
import json
import os
from pathlib import Path
import shutil

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

import app as original
from analysis_core import ROOT
from sprint import preview
from sprint.discovery.api import ImportBodyLimit, same_origin, router as discovery_router
from unified.bridge import attach
from unified.ghost_population import router as ghost_population_router

HERE = Path(__file__).resolve().parent


def survey_home():
    home = Path(os.environ.get('SHOLA_UNIFIED_HOME', HERE / 'local')).absolute()
    # Reject redirected stores and files before the original app loads or writes them.
    if any(p.is_symlink() for p in (home, *home.parents)):
        raise ValueError('Survey storage cannot use symbolic links.')
    home.mkdir(parents=True, exist_ok=True)
    if any(p.is_symlink() for p in home.rglob('*')):
        raise ValueError('Survey storage cannot contain symbolic links.')
    for result in home.glob('*/result.json'):
        data = json.loads(result.read_text(encoding='utf8'))
        if data.get('id') != result.parent.name:
            raise ValueError('Invalid survey storage.')
        if data['id'] != original.DEMO:
            for source in data.get('sources', {}).values():
                p = Path(source).resolve()
                if p.parent != result.parent.resolve() and not p.is_relative_to(original.PACK.resolve()):
                    raise ValueError('Survey source is outside local storage.')
    seed = ROOT / '.shola' / original.DEMO / 'result.json'
    target = home / original.DEMO / 'result.json'
    if not target.exists() and seed.is_file():
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(seed, target)
    return home


def create_app(*, allowed_hosts=("127.0.0.1", "localhost", "testserver")):
    home = survey_home()
    base = original.create_app(folder=home, demo=False)
    base.router.routes[:] = [route for route in base.router.routes if getattr(route, 'path', None) != '/']
    base.user_middleware[:] = [layer for layer in base.user_middleware
                              if layer.cls is not TrustedHostMiddleware]
    base.add_middleware(TrustedHostMiddleware, allowed_hosts=list(allowed_hosts))
    base.add_middleware(ImportBodyLimit)

    @base.middleware('http')
    async def protect(request, call_next):
        if request.method not in ('GET', 'HEAD', 'OPTIONS'):
            try:
                same_origin(request)
            except HTTPException as exc:
                return JSONResponse({'detail': exc.detail}, status_code=exc.status_code)
        return await call_next(request)

    # Reuse the preview's API and media handlers without its page or catchall.
    for route in preview.app.router.routes:
        path = getattr(route, 'path', '')
        if path.startswith(('/api/', '/clips/', '/media/', '/plot/')):
            base.router.routes.append(route)
    base.include_router(discovery_router)
    base.include_router(ghost_population_router)
    from unified.opinions import register
    register(base,home)

    @base.post('/api/unified/attach/{key}')
    async def attach_survey(key: str, request: Request):
        return await attach(key, home, request)

    @base.get('/lab/{name}')
    def lab_asset(name: str):
        types = {'preview.js': 'text/javascript', 'style.css': 'text/css',
                 'discovery.js': 'text/javascript', 'discovery.css': 'text/css'}
        if name not in types:
            raise HTTPException(404)
        return FileResponse(preview.VISUAL / name, media_type=types[name],
                            headers={'Cache-Control': 'no-store'})

    @base.get('/lab/assets/shola.png')
    def lab_art():
        return FileResponse(ROOT / 'web' / 'shola.png')

    static = HERE / 'static'
    if static.is_dir():
        base.mount('/unified', StaticFiles(directory=static), name='unified-static')

    def render(view):
        from unified.ui import page
        return HTMLResponse(page(view), headers={'Cache-Control': 'no-store'})

    @base.get('/', include_in_schema=False)
    def overview():
        return render('overview')

    for path in ('surveys', 'listen', 'wildlife', 'discovery', 'ghost-population'):
        def make_view(view):
            def show():
                return render(view)
            return show
        base.add_api_route('/' + path, make_view(path), methods=['GET'], include_in_schema=False)

    try:
        from unified.models import router
    except ModuleNotFoundError as exc:
        if exc.name != 'unified.models':
            raise
    else:
        base.include_router(router)
    return base


if __name__ == '__main__':
    import uvicorn
    print('Shola Unified: http://127.0.0.1:8888/', flush=True)
    uvicorn.run(create_app(), host='127.0.0.1', port=8888)
