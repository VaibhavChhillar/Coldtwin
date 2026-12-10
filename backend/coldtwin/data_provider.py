"""Data adapter interface for Below Eight (ColdTwin)."""

from __future__ import annotations

from abc import ABC, abstractmethod

from coldtwin.config import ColdTwinParams
from coldtwin.models import DistrictNetwork
from coldtwin.network import build_seeded_network


class DataProvider(ABC):
    """Abstract interface for supplying cold-chain network and sensor telemetry."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Human-readable identifier of the data source."""

    @property
    @abstractmethod
    def is_simulated(self) -> bool:
        """Whether telemetry originates from synthetic simulation."""

    @abstractmethod
    def get_network(self, seed: int | None = None) -> DistrictNetwork:
        """Return the initial district network and active consignments."""

    @abstractmethod
    def get_latest_telemetry(self) -> dict[str, dict[str, float | int]]:
        """Return latest per-cold-box temperature and lid-event readings."""


class SyntheticProvider(DataProvider):
    """Prototype data provider generating deterministic simulated telemetry."""

    def __init__(
        self, seed: int | None = None, params: ColdTwinParams | None = None
    ) -> None:
        self._seed = seed
        self._params = params
        self._network: DistrictNetwork | None = None

    @property
    def provider_name(self) -> str:
        return "synthetic_simulator"

    @property
    def is_simulated(self) -> bool:
        return True

    def get_network(self, seed: int | None = None) -> DistrictNetwork:
        used_seed = self._seed if seed is None else seed
        self._network = build_seeded_network(seed=used_seed, params=self._params)
        return self._network

    def get_latest_telemetry(self) -> dict[str, dict[str, float | int]]:
        if self._network is None:
            self.get_network()
        assert self._network is not None
        return {
            box.id: {
                "internal_temp": box.internal_temp,
                "coolant_remaining": box.coolant_remaining,
                "lid_open_events": box.lid_open_events,
            }
            for box in self._network.cold_boxes
        }


class ULIPProvider(DataProvider):
    """Stub adapter for future ULIP / real IoT cold-chain logger integration.

    This prototype does NOT connect to ULIP APIs or physical BLE/LoRaWAN
    temperature loggers. Calling any data method raises NotImplementedError.
    """

    @property
    def provider_name(self) -> str:
        return "ulip_stub"

    @property
    def is_simulated(self) -> bool:
        return False

    def get_network(self, seed: int | None = None) -> DistrictNetwork:
        """Not implemented: real ULIP logistics feed integration is out of prototype scope."""
        raise NotImplementedError(
            "ULIPProvider is a stub. Real ULIP / IoT cold-chain integration is not "
            "implemented in this prototype; use SyntheticProvider instead."
        )

    def get_latest_telemetry(self) -> dict[str, dict[str, float | int]]:
        """Not implemented: real IoT logger ingestion is out of prototype scope."""
        raise NotImplementedError(
            "ULIPProvider is a stub. Real hardware telemetry ingestion is not "
            "implemented in this prototype; use SyntheticProvider instead."
        )
