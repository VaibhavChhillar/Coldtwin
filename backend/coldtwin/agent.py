"""Plain-language explainer and field-message drafter for Below Eight (ColdTwin)."""

from __future__ import annotations

import json
import os
from typing import Any

from dotenv import load_dotenv

from coldtwin.config import PROJECT_ROOT

load_dotenv(PROJECT_ROOT / ".env")

DEFAULT_CLAUDE_MODEL = "claude-sonnet-5-5"

AGENT_SYSTEM_PROMPT = (
    "You are the operations narrator for Below Eight (ColdTwin), a last-mile vaccine "
    "cold-chain digital twin serving a district immunization manager. Explain the twin's "
    "state in plain, clear sentences and draft a concise field-team dispatch message.\n\n"
    "STRICT RULE: Use ONLY the numbers and identifiers provided in the JSON context. "
    "Round decimal figures to 1 decimal place. NEVER invent, estimate, extrapolate, or "
    "fabricate any temperatures, dose counts, times, delays, or CO2 figures. Never claim "
    "shipments are all safe if any consignment is red or spoiled.\n\n"
    'Respond with valid JSON containing exactly two keys: "explanation" (3 to 4 plain '
    'sentences) and "field_message" (a short, clear field dispatch message under 280 characters).'
)


def _r1(val: Any) -> float:
    return round(float(val or 0.0), 1)


def build_agent_context(
    network_state: dict[str, Any],
    recommendations_payload: dict[str, Any],
    consignment_id: str | None = None,
) -> dict[str, Any]:
    """Extract only grounded twin state and optimiser numbers (rounded to 1 decimal)."""
    consignments = [
        {
            "id": c["id"],
            "destination": c["destination"],
            "doses": int(c["doses"]),
            "status": c["status"],
            "gauge_status": c["gauge_status"],
            "internal_temp_c": _r1(c["internal_temp"]),
            "predicted_tte_min": _r1(c["predicted_tte_min"]),
            "expected_delay_min": _r1(c["expected_delay_min"]),
            "lid_open_events": int(c["lid_open_events"]),
        }
        for c in network_state.get("consignments", [])
        if consignment_id is None or c["id"] == consignment_id
    ]

    recs = []
    for r in recommendations_payload.get("recommendations", [])[:3]:
        act = r["action"]
        recs.append(
            {
                "rank": int(r["rank"]),
                "action_type": act["action_type"],
                "target_consignment_id": act.get("target_consignment_id"),
                "hub_id": act.get("hub_id"),
                "description": act.get("description"),
                "doses_saved": int(r["doses_saved"]),
                "delay_added_min": _r1(r["delay_added_min"]),
                "co2_change_kg": _r1(r["co2_change_kg"]),
                "weighted_score": _r1(r["weighted_score"]),
            }
        )

    m = network_state.get("metrics", {})
    return {
        "sim_time_min": _r1(network_state.get("sim_time_min", 0.0)),
        "total_doses": int(
            network_state.get(
                "total_doses",
                sum(int(c["doses"]) for c in network_state.get("consignments", [])),
            )
        ),
        "active_scenarios": [
            {
                "type": s["type"],
                "target": s["target"],
                "severity": _r1(s["severity"]),
            }
            for s in network_state.get("active_scenarios", [])
        ],
        "metrics": {
            "delivered_doses": int(m.get("delivered_doses", 0)),
            "preserved_doses": int(m.get("preserved_doses", 0)),
            "spoiled_doses": int(m.get("spoiled_doses", 0)),
            "spoilage_events": int(m.get("spoilage_events", 0)),
            "total_delay_min": _r1(m.get("total_delay_min", 0.0)),
            "total_co2_kg": _r1(m.get("total_co2_kg", 0.0)),
        },
        "consignments": consignments,
        "top_recommendations": recs,
    }


def build_templated_response(ctx: dict[str, Any]) -> dict[str, Any]:
    """Deterministic template fallback built strictly from ctx numbers (1-decimal)."""
    sim_t = _r1(ctx["sim_time_min"])
    cons = ctx["consignments"]
    spoiled = [c for c in cons if c["status"] == "spoiled"]
    at_risk = [
        c
        for c in cons
        if c["gauge_status"] in ("red", "amber") or c["status"] == "spoiled"
    ]
    scenarios = ctx["active_scenarios"]
    recs = ctx["top_recommendations"]
    metrics = ctx["metrics"]

    if at_risk:
        worst = min(at_risk, key=lambda c: c["predicted_tte_min"])
        scen_desc = (
            ", ".join(
                f"{s['type'].replace('_', ' ')} on {s['target']}" for s in scenarios
            )
            if scenarios
            else "route thermal stress"
        )
        s1 = (
            f"At {sim_t:.1f} minutes into the shift, {len(at_risk)} shipment(s) are at risk "
            f"or compromised due to {scen_desc}."
        )
        s2 = (
            f"The highest-priority shipment is {worst['id']} to {worst['destination']} "
            f"({worst['doses']} doses), reading {worst['internal_temp_c']:.1f} C with "
            f"{worst['predicted_tte_min']:.1f} minutes until excursion and "
            f"{worst['expected_delay_min']:.1f} minutes expected delay."
        )
        if recs:
            top = recs[0]
            s3 = (
                f"The top recommended step is {top['description']}, which saves "
                f"{top['doses_saved']} doses with {top['delay_added_min']:.1f} minutes delay "
                f"change and {top['co2_change_kg']:.1f} kg CO2 change."
            )
            field_msg = (
                f"COLDTWIN ({sim_t:.1f}m): {worst['id']} at {worst['internal_temp_c']:.1f}C "
                f"(TTE {worst['predicted_tte_min']:.1f}m). {top['description']}. Keep box sealed."
            )
        elif spoiled:
            s3 = (
                f"{len(spoiled)} shipment(s) totaling {metrics['spoiled_doses']} doses have "
                f"already exceeded 8.0 C, and no remaining route or hub action can recover them."
            )
            field_msg = (
                f"COLDTWIN ALERT ({sim_t:.1f}m): Quarantine {worst['id']} "
                f"({worst['internal_temp_c']:.1f}C > 8.0C). Protect remaining intact boxes."
            )
        else:
            s3 = (
                f"{metrics['spoilage_events']} spoilage event(s) and {metrics['spoiled_doses']} "
                f"spoiled doses are recorded; monitor remaining hold times closely."
            )
            field_msg = (
                f"COLDTWIN ({sim_t:.1f}m): {worst['id']} at {worst['internal_temp_c']:.1f}C "
                f"(TTE {worst['predicted_tte_min']:.1f}m). Keep lid closed and expedite transit."
            )
        s4 = "All figures come directly from simulated twin telemetry."
        explanation = f"{s1} {s2} {s3} {s4}"
    else:
        explanation = (
            f"At {sim_t:.1f} minutes into the shift, all {len(cons)} active shipments are "
            f"holding within the 2-8 C range with {metrics['spoilage_events']} spoilage events. "
            f"A total of {metrics['delivered_doses']} of {ctx['total_doses']} doses are delivered, "
            f"with {metrics['total_co2_kg']:.1f} kg CO2 emitted so far. No route changes are needed."
        )
        field_msg = (
            f"COLDTWIN ({sim_t:.1f}m): All {len(cons)} shipments within 2-8C. "
            f"Continue planned routes and keep lids closed."
        )

    return {
        "explanation": explanation,
        "field_message": field_msg,
        "source": "template_fallback",
        "model": None,
        "context_used": ctx,
    }


def _parse_json_payload(raw_text: str) -> dict[str, str] | None:
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 3:
            text = "\n".join(lines[1:-1]).strip()
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return None
    if (
        isinstance(parsed, dict)
        and isinstance(parsed.get("explanation"), str)
        and isinstance(parsed.get("field_message"), str)
    ):
        return {
            "explanation": parsed["explanation"].strip(),
            "field_message": parsed["field_message"].strip(),
        }
    return None


def explain_and_draft(
    network_state: dict[str, Any],
    recommendations_payload: dict[str, Any],
    consignment_id: str | None = None,
    client: Any | None = None,
) -> dict[str, Any]:
    """Generate plain-language explanation + field message using Anthropic or fallback."""
    ctx = build_agent_context(
        network_state=network_state,
        recommendations_payload=recommendations_payload,
        consignment_id=consignment_id,
    )

    api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
    model_name = os.getenv("CLAUDE_MODEL", "").strip() or DEFAULT_CLAUDE_MODEL

    if client is None and (
        not api_key
        or api_key.lower() in {"none", "null", "unset", "not-set", "placeholder"}
    ):
        return build_templated_response(ctx)

    try:
        if client is None:
            import anthropic

            client = anthropic.Anthropic(
                api_key=api_key, timeout=5.0, max_retries=0
            )

        response = client.messages.create(
            model=model_name,
            max_tokens=350,
            temperature=0.0,
            system=AGENT_SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": (
                        "Explain this digital twin state and draft the field message "
                        f"using ONLY these numbers:\n{json.dumps(ctx, indent=2)}"
                    ),
                }
            ],
        )
        text_blocks = [
            getattr(block, "text", "")
            for block in getattr(response, "content", [])
            if getattr(block, "type", "text") == "text"
        ]
        parsed = _parse_json_payload("\n".join(text_blocks))
        if parsed is None:
            return build_templated_response(ctx)

        return {
            "explanation": parsed["explanation"],
            "field_message": parsed["field_message"],
            "source": "anthropic",
            "model": model_name,
            "context_used": ctx,
        }
    except Exception:
        return build_templated_response(ctx)
