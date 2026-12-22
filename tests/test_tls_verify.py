"""HTTPS 证书校验回归：不能只信任打包时导出的静态 CA 快照。"""

from __future__ import annotations

from pathlib import Path

from src.opgg import client as opgg_client


class _FakeContext:
    def __init__(self) -> None:
        self.loaded: list[str] = []

    def load_verify_locations(self, cafile: str | None = None, **kwargs) -> None:
        self.loaded.append(str(cafile))


def test_verify_option_prefers_live_system_context_and_merges_bundle(
        monkeypatch, tmp_path: Path) -> None:
    """系统证书库会包含后来新增的代理根证书；静态 bundle 只作补充。"""
    import ssl

    fake = _FakeContext()
    calls: list[str] = []

    def fake_create_default_context():
        calls.append("system")
        return fake

    bundle = tmp_path / "windows_ca_bundle.pem"
    bundle.write_text("dummy", encoding="utf-8")
    monkeypatch.setattr(opgg_client, "CA_BUNDLE", bundle)
    monkeypatch.setattr(ssl, "create_default_context", fake_create_default_context)

    result = opgg_client.verify_option()

    assert result is fake
    assert calls == ["system"]
    assert fake.loaded == [str(bundle)]


def test_verify_option_falls_back_to_bundle_if_system_context_fails(
        monkeypatch, tmp_path: Path) -> None:
    import ssl

    bundle = tmp_path / "windows_ca_bundle.pem"
    bundle.write_text("dummy", encoding="utf-8")
    monkeypatch.setattr(opgg_client, "CA_BUNDLE", bundle)

    def boom():
        raise RuntimeError("no system store")

    monkeypatch.setattr(ssl, "create_default_context", boom)
    assert opgg_client.verify_option() == str(bundle)


def test_verify_option_ignores_bad_bundle_and_keeps_system_context(
        monkeypatch, tmp_path: Path) -> None:
    import ssl

    class _BadBundleContext(_FakeContext):
        def load_verify_locations(self, cafile=None, **kwargs):
            raise ValueError("bad pem")

    fake = _BadBundleContext()
    monkeypatch.setattr(opgg_client, "CA_BUNDLE", tmp_path / "missing.pem")
    monkeypatch.setattr(ssl, "create_default_context", lambda: fake)
    assert opgg_client.verify_option() is fake
    assert fake.loaded == []          # bundle 不存在时不加载，不抛异常

