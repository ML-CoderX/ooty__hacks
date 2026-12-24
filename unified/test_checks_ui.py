import shutil
import subprocess
from pathlib import Path

import pytest


def test_cross_check_region_geometry_and_safe_text():
    if not shutil.which("node"):
        pytest.skip("Node is required for browser logic")
    script = Path(__file__).parent / "static" / "check.js"
    source = script.read_text(encoding="utf8")
    assert "Sound types" in source and "Species suggestions" not in source
    assert "cosine similarity" in source and "data.visual" in source
    subprocess.run(
        ["node", "-e", """
const assert = require('node:assert/strict');
const {regionStyle, escapeText, matchingEvents, nearbyMarkup} = require(process.argv[1]);
assert.equal(regionStyle([0.1, 0.2, 0.6, 0.8]), 'left:10%;top:20%;width:50%;height:60%');
assert.equal(regionStyle([0.8, 0.1, 0.2, 0.5]), '');
assert.equal(escapeText('<img onerror="x">'), '&lt;img onerror=&quot;x&quot;&gt;');
const rows = [{id:'a',kind:'audio',name:'Night call'}, {id:'b',kind:'audio',category:'rain',name:'Rain'}, {id:'c',kind:'image',name:'Camera 1'}];
assert.deepEqual(matchingEvents(rows, 'audio', 'CALL').map(r=>r.id), ['a']);
assert.deepEqual(matchingEvents(rows, 'rain', '').map(r=>r.id), ['b']);
assert.deepEqual(matchingEvents(rows, 'image', '').map(r=>r.id), ['c']);
assert.match(nearbyMarkup([{name:'Owl <x>',score:0.123}]), /Owl &amp;|Owl &lt;x&gt;/);
assert.match(nearbyMarkup([{name:'Owl',score:0.123}]), /0.123/);
assert.equal(nearbyMarkup([]), '');
""", str(script.resolve())],
        check=True,
    )
