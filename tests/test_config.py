import pytest

from config import ConfigError, load_config


def test_load_ok(tmp_path):
    cfg = load_config({"DISCORD_TOKEN": "abc.def", "CHANNEL_ID": "123456"}, base_dir=tmp_path)
    assert cfg.channel_id == 123456
    assert cfg.token == "abc.def"
    assert cfg.data_dir == tmp_path / "data"


@pytest.mark.parametrize("env,missing", [
    ({"CHANNEL_ID": "1"}, "DISCORD_TOKEN"),
    ({"DISCORD_TOKEN": "  ", "CHANNEL_ID": "1"}, "DISCORD_TOKEN"),
    ({"DISCORD_TOKEN": "x"}, "CHANNEL_ID"),
    ({"DISCORD_TOKEN": "x", "CHANNEL_ID": "general"}, "CHANNEL_ID"),
])
def test_missing_or_bad_values(env, missing, tmp_path):
    with pytest.raises(ConfigError) as e:
        load_config(env, base_dir=tmp_path)
    assert missing in str(e.value)


def test_token_not_in_repr(tmp_path):
    cfg = load_config({"DISCORD_TOKEN": "super-secret", "CHANNEL_ID": "1"}, base_dir=tmp_path)
    assert "super-secret" not in repr(cfg)
