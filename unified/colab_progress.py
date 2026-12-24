"""Paste into Colab after the launcher. Call session04_progress() to run the pilot."""

import subprocess


def worker_command(config, bundle_sha, action='pilot', approve='', overlap=0):
    required = {'pilot': '', 'full': 'EXTRACT'}
    if action not in required or approve != required[action]:
        raise ValueError('Action requires its explicit approval')
    _, runtime, s03, project, support, python = config
    entry = ("import runpy, sys; sys.path.insert(0, sys.argv.pop(1));"
             "runpy.run_module('training.features.runner', run_name='__main__')")
    return [str(python), '-I', '-u', '-B', '-c', entry, str(support), action,
            '--support', str(support), '--runtime', str(runtime), '--drive', str(project),
            '--session03-runtime', str(s03), '--bundle-sha256', bundle_sha,
            '--approve', approve, '--overlap', str(overlap)]


def session04_progress(action='pilot', *, approve='', overlap=0):
    config = globals().get('_SESSION04_CONFIG')
    if config is None:
        raise RuntimeError('Run the Session 04 launcher first')
    command = worker_command(config, globals()['SESSION04_BUNDLE_SHA256'], action, approve, overlap)
    archive, _, _, _, support, _ = config
    globals()['activate_bundle'](archive, support, globals()['SESSION04_BUNDLE_SHA256'])
    print(f'Starting Session 04 {action}', flush=True)
    with subprocess.Popen(command, cwd=support, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, bufsize=1) as process:
        try:
            for line in process.stdout:
                print(line, end='', flush=True)
            code = process.wait()
        except KeyboardInterrupt:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
            raise
        if code:
            raise subprocess.CalledProcessError(code, command)
