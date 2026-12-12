import os, stat, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import factory

def test_seats_and_mandates():
    assert factory.SEATS == ("driver", "planner", "builder", "checker")
    for s in factory.SEATS:
        assert len(factory.mandate(s)) > 50

def test_missing_env_names_only(monkeypatch):
    for k in list(os.environ):
        if k.startswith(("BAND_", "MODEL_")):
            monkeypatch.delenv(k, raising=False)
    missing = factory.missing_env()
    assert "BAND_DRIVER_API_KEY" in missing and len(missing) == 11

def test_simulate_reject_then_pass():
    log = factory.simulate("job x", [False, True])
    assert any("TOLAK" in l for l in log) and log[-1] == "driver: selesai"

def test_write_agent_config_mode600(tmp_path, monkeypatch):
    for s in factory.SEATS:
        monkeypatch.setenv(f"BAND_{s.upper()}_AGENT_ID", "id-" + s)
        monkeypatch.setenv(f"BAND_{s.upper()}_API_KEY", "dummy-" + s)
    monkeypatch.setenv("MODEL_BASE_URL", "http://localhost")
    monkeypatch.setenv("MODEL_API_KEY", "dummy")
    monkeypatch.setenv("MODEL_NAME", "dummy-model")
    path = factory.write_agent_config(tmp_path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    text = path.read_text()
    for s in factory.SEATS:
        assert f"{s}:" in text
