"""Tests for enterprise telemetry configuration fields."""

import os

import pytest

from configs.app_config import DifyConfig


def test_enterprise_telemetry_config_defaults(monkeypatch: pytest.MonkeyPatch):
    """Enterprise telemetry fields have correct defaults when not set."""
    os.environ.clear()

    monkeypatch.setenv("DB_TYPE", "postgresql")
    monkeypatch.setenv("DB_USERNAME", "postgres")
    monkeypatch.setenv("DB_PASSWORD", "postgres")
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_PORT", "5432")
    monkeypatch.setenv("DB_DATABASE", "dify")

    config = DifyConfig()

    # Existing enterprise field
    assert config.ENTERPRISE_ENABLED is False

    # New telemetry fields — all off / empty by default
    assert config.ENTERPRISE_TELEMETRY_ENABLED is False
    assert config.ENTERPRISE_OTLP_ENDPOINT == ""
    assert config.ENTERPRISE_OTLP_HEADERS == ""
    assert config.ENTERPRISE_INCLUDE_CONTENT is True
    assert config.ENTERPRISE_SERVICE_NAME == "dify"
    assert config.ENTERPRISE_OTEL_SAMPLING_RATE == 1.0


def test_enterprise_telemetry_config_from_env(monkeypatch: pytest.MonkeyPatch):
    """Enterprise telemetry fields are populated from environment variables."""
    os.environ.clear()

    monkeypatch.setenv("DB_TYPE", "postgresql")
    monkeypatch.setenv("DB_USERNAME", "postgres")
    monkeypatch.setenv("DB_PASSWORD", "postgres")
    monkeypatch.setenv("DB_HOST", "localhost")
    monkeypatch.setenv("DB_PORT", "5432")
    monkeypatch.setenv("DB_DATABASE", "dify")

    # Set enterprise telemetry env vars
    monkeypatch.setenv("ENTERPRISE_ENABLED", "true")
    monkeypatch.setenv("ENTERPRISE_TELEMETRY_ENABLED", "true")
    monkeypatch.setenv("ENTERPRISE_OTLP_ENDPOINT", "https://otel.example.com:4318")
    monkeypatch.setenv("ENTERPRISE_OTLP_HEADERS", "Authorization=Bearer tok,X-Org=acme")
    monkeypatch.setenv("ENTERPRISE_INCLUDE_CONTENT", "false")
    monkeypatch.setenv("ENTERPRISE_SERVICE_NAME", "dify-prod")
    monkeypatch.setenv("ENTERPRISE_OTEL_SAMPLING_RATE", "0.5")

    config = DifyConfig()

    assert config.ENTERPRISE_ENABLED is True
    assert config.ENTERPRISE_TELEMETRY_ENABLED is True
    assert config.ENTERPRISE_OTLP_ENDPOINT == "https://otel.example.com:4318"
    assert config.ENTERPRISE_OTLP_HEADERS == "Authorization=Bearer tok,X-Org=acme"
    assert config.ENTERPRISE_INCLUDE_CONTENT is False
    assert config.ENTERPRISE_SERVICE_NAME == "dify-prod"
    assert config.ENTERPRISE_OTEL_SAMPLING_RATE == 0.5
