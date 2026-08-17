# -*- coding: utf-8 -*-
"""配置加载与校验单元测试。"""
import pytest

from src.config import ConfigError, Settings, load_config


def test_validate_missing_app_key():
    s = Settings(app_key="", app_secret="", store_name="核算中心")
    with pytest.raises(ConfigError):
        s.validate()


def test_validate_missing_store():
    s = Settings(app_key="ak", app_secret="as", store_name="")
    with pytest.raises(ConfigError):
        s.validate()


def test_validate_ok_with_store_name():
    s = Settings(app_key="ak", app_secret="as", store_name="核算中心")
    s.validate()  # 不应抛异常


def test_env_overrides_yaml(monkeypatch, tmp_path):
    yaml_path = tmp_path / "config.yaml"
    yaml_path.write_text("store_name: 测试店\nschedule_days: 3\n", encoding="utf-8")

    monkeypatch.setenv("CONFIG_PATH", str(yaml_path))
    monkeypatch.setenv("DINGTALK_APP_KEY", "ak")
    monkeypatch.setenv("DINGTALK_APP_SECRET", "as")
    monkeypatch.setenv("STORE_NAME", "环境变量店")
    monkeypatch.setenv("SCHEDULE_DAYS", "9")

    cfg = load_config()
    assert cfg.store_name == "环境变量店"
    assert cfg.schedule_days == 9
    assert cfg.stream_enabled is True


def test_invalid_schedule_days_rejected():
    s = Settings(app_key="ak", app_secret="as", store_name="核算中心", schedule_days=0)
    with pytest.raises(ConfigError):
        s.validate()
