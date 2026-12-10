"""Tests for DataProvider interface, SyntheticProvider, and ULIPProvider stub."""

import pytest

from coldtwin.data_provider import DataProvider, SyntheticProvider, ULIPProvider


def test_synthetic_provider_contract() -> None:
    provider: DataProvider = SyntheticProvider(seed=42)
    assert provider.is_simulated is True
    assert provider.provider_name == "synthetic_simulator"

    net = provider.get_network()
    assert len(net.nodes) == 8

    telemetry = provider.get_latest_telemetry()
    assert len(telemetry) == 5
    assert "BOX_01" in telemetry
    assert "internal_temp" in telemetry["BOX_01"]


def test_ulip_stub_raises_not_implemented() -> None:
    stub = ULIPProvider()
    assert stub.is_simulated is False
    with pytest.raises(NotImplementedError):
        stub.get_network()
    with pytest.raises(NotImplementedError):
        stub.get_latest_telemetry()
