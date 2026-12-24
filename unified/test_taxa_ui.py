import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient


def test_species_explorer_is_served(tmp_path, monkeypatch):
    monkeypatch.setenv("SHOLA_UNIFIED_HOME", str(tmp_path / "survey"))
    from unified.server import create_app
    with TestClient(create_app()) as client:
        response = client.get("/unified/taxa.js")
        assert response.status_code == 200
        assert "javascript" in response.headers["content-type"]
        if not shutil.which("node"):
            pytest.skip("Node is required for browser logic")
        subprocess.run(["node", "-"], input=response.text + """
const assert = require('node:assert/strict');
const rows = [
    {kind:'image', predictions:[{name:'Bobcat'}]},
    {kind:'audio', predictions:[{name:'Owl'}, {name:'Frog'}]}
];
const labels = {Owl:'Aves', Frog:'Amphibia'};
assert.deepEqual(matchEvidence(rows, labels, 'Camera', 'bob'), [rows[0]]);
assert.deepEqual(matchEvidence(rows, labels, 'Amphibians', 'FROG'), [rows[1]]);
assert.deepEqual(matchEvidence(rows, labels, 'Birds', 'frog'), []);
""", text=True, check=True)
