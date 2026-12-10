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
    "cold-chain digital twin. Your job is to explain the twin's state in plain language "
    "and draft a concise field-team dispatch message.\n\n"
    "STRICT RULE: Use ONLY the numbers and identifiers provided in the JSON context. "
    "NEVER invent, estimate, extrapolate, or fabricate any temperatures, dose counts, "
    "times, delays, or CO2 figures.\n\n"
    'Respond with valid JSON containing exactly two keys: "explanation" (3 to 4 plain '
    'sentences) and "field_message" (a short, clear field dispatch message under 280 characters).'
)


def build_agent_context(
    network_state: dict[str, Any],
    recommendations_payload: dict[str, Any],
    consignment_id: str | None = None,
) -> dict[str, Any]:
    """Extract only grounded twin state and optimiser numbers for the agent."""
    consignments = [
        {
            "id": c["id"],
            "destination": c["destination"],
            "doses": c["doses"],
            "status": c["status"],
            "gauge_status": c["gauge_status"],
            "internal_temp_c": c["internal_temp"],
            "predicted_tte_min": c["predicted_tte_min"],
            "expected_delay_min": c["expected_delay_min"],
            "lid_open_events": c["lid_open_events"],
        }
        for c in network_state.get("consignments", [])
        if consignment_id is None or c["id"] == consignment_id
    ]

    recs = []
    for r in recommendations_payload.get("recommendations", [])[:3]:
        act = r["action"]
        recs.append(
            {
                "rank": r["rank"],
                "action_type": act["action_type"],
                "target_consignment_id": act.get("target_consignment_id"),
                "hub_id": act.get("hub_id"),
                "description": act.get("description"),
                "doses_saved": r["doses_saved"],
                "delay_added_min": r["delay_added_min"],
                "co2_change_kg": r["co2_change_kg"],
                "weighted_score": r["weighted_score"],
            }
        )

    m = network_state.get("metrics", {})
    return {
        "sim_time_min": network_state.get("sim_time_min", 0.0),
        "active_scenarios": [
            {
                "type": s["type"],
                "target": s["target"],
                "severity": s["severity"],
            }
            for s in network_state.get("active_scenarios", [])
        ],
        "metrics": {
            "delivered_doses": m.get("delivered_doses", 0),
            "preserved_doses": m.get("preserved_doses", 0),
            "spoiled_doses": m.get("spoiled_doses", 0),
            "spoilage_events": m.get("spoilage_events", 0),
            "total_delay_min": m.get("total_delay_min", 0.0),
            "total_co2_kg": m.get("total_co2_kg", 0.0),
        },
        "consignments": consignments,
        "top_recommendations": recs,
    }


def build_templated_response(ctx: dict[str, Any]) -> dict[str, Any]:
    """Deterministic template fallback built strictly from ctx numbers."""
    sim_t = ctx["sim_time_min"]
    cons = ctx["consignments"]
    at_risk = [c for c in cons if c["gauge_status"] in ("red", "amber")]
    scenarios = ctx["active_scenarios"]
    recs = ctx["top_recommendations"]
    metrics = ctx["metrics"]

    if at_risk:
        worst = min(at_risk, key=lambda c: c["predicted_tte_min"])
        scen_desc = (
            ", ".join(f"{s['type']} on {s['target']}" for s in scenarios)
            if scenarios
            else "route thermal stress"
        )
        s1 = (
            f"At {sim_t} minutes into the shift, {len(at_risk)} consignment(s) are flagged at risk "
            f"due to {scen_desc}."
        )
        s2 = (
            f"Highest priority is {worst['id']} to {worst['destination']} ({worst['doses']} doses), "
            f"currently at {worst['internal_temp_c']} C with predicted time-to-excursion of "
            f"{worst['predicted_tte_min']} minutes and expected delay of {worst['expected_delay_min']} minutes."
        )
        if recs:
            top = recs[0]
            s3 = (
                f"The top-ranked action is {top['description']}, projected to save {top['doses_saved']} "
                f"doses with {top['delay_added_min']} minutes delay change and {top['co2_change_kg']} kg CO2 change."
            )
            field_msg = (
                f"COLDTWIN ALERT ({sim_t}m): {worst['id']} ({worst['doses']} doses, {worst['internal_temp_c']}C, "
                f"TTE {worst['predicted_tte_min']}m). Action: {top['description']}. Keep cold box sealed."
            )
        else:
            s3 = (
                f"Currently {metrics['spoilage_events']} spoilage event(s) and {metrics['spoiled_doses']} "
                f"spoiled doses are recorded; monitor hold times closely."
            )
            field_msg = (
                f"COLDTWIN ALERT ({sim_t}m): {worst['id']} at {worst['internal_temp_c']}C "
                f"(TTE {worst['predicted_tte_min']}m). Keep lid closed and expedite transit."
            )
        s4 = "All figures reflect current simulated digital-twin telemetry."
        explanation = f"{s1} {s2} {s3} {s4}"
    else:
        explanation = (
            f"At {sim_t} minutes into the shift, all {len(cons)} monitored consignments are within safe "
            f"2-8 C operating margins with {metrics['spoilage_events']} spoilage events. "
            f"Delivered doses stand at {metrics['delivered_doses']} with fleet emissions of "
            f"{metrics['total_co2_kg']} kg CO2. No intervention is currently required."
        )
        field_msg = (
            f"COLDTWIN UPDATE ({sim_t}m): All {len(cons)} shipments green (0 spoilage events). "
            f"Maintain standard routes and keep cold-box lids closed."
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

    if client is None and not api_key:
        return build_templated_response(ctx)

    try:
        if client is None:
            import anthropic

            client = anthropic.Anthropic(api_key=api_key, timeout=8.0)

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
