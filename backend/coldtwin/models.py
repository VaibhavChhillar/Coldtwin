"""Domain models for Below Eight (ColdTwin)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

NodeType = Literal["depot", "hub", "health_centre"]
VehicleStatus = Literal["idle", "en_route", "delayed", "arrived", "transferred"]
ConsignmentStatus = Literal["in_transit", "delivered", "at_hub_cold_store", "spoiled"]
ScenarioType = Literal["road_washout", "heatwave", "hub_power_failure"]


class Node(BaseModel):
    """Facility in the district vaccine distribution graph."""

    id: str
    name: str
    type: NodeType
    lat: float = Field(..., ge=-90.0, le=90.0)
    lng: float = Field(..., ge=-180.0, le=180.0)
    has_cold_store: bool = False
    cold_store_active: bool = True
    ambient_temp_c: float = 29.0


class Route(BaseModel):
    """Directed road segment between two nodes."""

    id: str
    from_node: str
    to_node: str
    distance_km: float = Field(..., gt=0.0)
    road_quality: float = Field(..., ge=0.0, le=1.0)
    base_speed_kmh: float = Field(..., gt=0.0)
    delay_multiplier: float = Field(1.0, ge=1.0)
    blocked: bool = False

    def effective_speed_kmh(self) -> float:
        """Compute current effective travel speed along this road segment."""
        if self.blocked:
            return 0.0
        # Road quality scales base speed down on rough mountain stretches (min floor 0.25).
        quality_factor = max(0.25, self.road_quality)
        return (self.base_speed_kmh * quality_factor) / self.delay_multiplier


class ColdBox(BaseModel):
    """Insulated passive vaccine carrier / cold box."""

    id: str
    insulation_factor: float = Field(..., gt=0.0)
    coolant_capacity: float = Field(..., ge=0.0)
    coolant_remaining: float = Field(..., ge=0.0)
    internal_temp: float
    lid_open_events: int = Field(0, ge=0)

    @model_validator(mode="after")
    def _cap_coolant_remaining(self) -> "ColdBox":
        if self.coolant_remaining > self.coolant_capacity:
            self.coolant_remaining = self.coolant_capacity
        return self


class Vehicle(BaseModel):
    """Delivery vehicle executing an ordered node-by-node route plan."""

    id: str
    route_plan: list[str] = Field(..., min_length=1)
    cold_box_id: str
    current_node_id: str
    route_index: int = Field(0, ge=0)
    progress_on_leg_km: float = Field(0.0, ge=0.0)
    status: VehicleStatus = "en_route"
    target_hub_id: str | None = None
    refresh_coolant_at_hub_id: str | None = None
    speed_override_kmh: float | None = None


class Consignment(BaseModel):
    """Vaccine shipment bound for a remote health centre."""

    id: str
    destination: str
    doses: int = Field(..., gt=0)
    cold_box_id: str
    vehicle_id: str
    planned_eta_min: float = Field(..., ge=0.0)
    status: ConsignmentStatus = "in_transit"
    delivered_at_min: float | None = None
    staged_at_min: float | None = None
    spoiled: bool = False


class Scenario(BaseModel):
    """Disruption event injected into the digital twin."""

    id: str
    type: ScenarioType
    start_time: float = Field(..., ge=0.0)
    duration: float = Field(..., gt=0.0)
    severity: float = Field(..., gt=0.0, le=1.0)
    target: str


class DistrictNetwork(BaseModel):
    """Complete seeded state of the fictional district cold-chain network."""

    district_name: str
    coordinates_note: str
    seed: int
    nodes: list[Node]
    routes: list[Route]
    cold_boxes: list[ColdBox]
    vehicles: list[Vehicle]
    consignments: list[Consignment]

    def node_map(self) -> dict[str, Node]:
        return {n.id: n for n in self.nodes}

    def get_route(self, from_node: str, to_node: str) -> Route | None:
        for route in self.routes:
            if route.from_node == from_node and route.to_node == to_node:
                return route
        return None

    def neighbors(self, node_id: str) -> list[Route]:
        return [r for r in self.routes if r.from_node == node_id]
