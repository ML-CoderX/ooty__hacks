from pathlib import Path

def test_demo_instructions_and_loader():
    guide=Path("ORCHESTRATE.md").read_text(encoding="utf8")
    for phrase in ["Hour 12","ChatGPT","OpenCode","Antigravity","pytest --last-failed","rollback","SIM-01","4,500","Prompt 8"]:
        assert phrase in guide
    assert "app.py" in Path("Start-Shola.cmd").read_text()
    for name in ("bird.onnx","labels.csv","dino.onnx","species.onnx","species.txt"):
        assert (Path("models")/name).stat().st_size>100000
