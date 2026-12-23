import pytest
import yaml

from race import config as rc
from sim import config as sc

PATH = "configs/config.yaml"


def test_shipped_config_matches_code_defaults():
    """configs/config.yaml is the documented source of truth: it must load and equal the built-in defaults."""
    assert rc.load_vision(PATH) == rc.VisionConfig()
    assert rc.load_control(PATH) == rc.ControlConfig()
    assert rc.load_run(PATH) == rc.RunConfig()
    assert rc.load_car(PATH) == rc.CarConfig()
    assert rc.load_safety(PATH) == rc.SafetyConfig()
    assert sc.load_sim_config(PATH) == sc.SimConfig()


@pytest.mark.parametrize("section,loader", [("vision", rc.load_vision), ("control", rc.load_control), ("sim", sc.load_sim_config)])
def test_typos_in_config_are_rejected(tmp_path, section, loader):
    p = tmp_path / "c.yaml"
    p.write_text(yaml.safe_dump({section: {"not_an_option": 1}}))
    with pytest.raises(ValueError, match="not_an_option"):
        loader(p)


def test_missing_config_file_gives_defaults(tmp_path):
    assert rc.load_control(tmp_path / "nope.yaml") == rc.ControlConfig()
