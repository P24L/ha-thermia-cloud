"""Repair issues. None of them is fixable from inside Home Assistant; they explain what to do."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN

NEW_MODEL_URL = "https://github.com/P24L/ha-thermia-cloud/issues/new?template=new-model.yml"


def _create(
    hass: HomeAssistant,
    issue_id: str,
    key: str,
    severity: ir.IssueSeverity,
    *,
    learn_more_url: str | None = None,
    **placeholders: str,
) -> None:
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        is_fixable=False,
        severity=severity,
        learn_more_url=learn_more_url,
        translation_key=key,
        translation_placeholders=placeholders,
    )


def sync_policy_acceptance(hass: HomeAssistant, entry_id: str, required: bool) -> None:
    """Thermia wants the user to accept new terms in the web app before login works again."""
    issue_id = f"policy_acceptance_required_{entry_id}"
    if required:
        _create(hass, issue_id, "policy_acceptance_required", ir.IssueSeverity.ERROR)
    else:
        ir.async_delete_issue(hass, DOMAIN, issue_id)


def sync_discovery_empty(
    hass: HomeAssistant, entry_id: str, installation_id: int, empty: bool
) -> None:
    """The cloud returned no registers at all for an installation."""
    issue_id = f"discovery_empty_{entry_id}_{installation_id}"
    if empty:
        _create(hass, issue_id, "discovery_empty", ir.IssueSeverity.WARNING)
    else:
        ir.async_delete_issue(hass, DOMAIN, issue_id)


def sync_vanished(
    hass: HomeAssistant, entry_id: str, installation_id: int, long_missing: list[str]
) -> None:
    """Registers that have been missing for a long time (the entities stay ``unavailable``)."""
    issue_id = f"register_vanished_{entry_id}_{installation_id}"
    if long_missing:
        _create(
            hass,
            issue_id,
            "register_vanished",
            ir.IssueSeverity.WARNING,
            registers=", ".join(sorted(set(long_missing))),
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, issue_id)


def sync_unknown_settings(
    hass: HomeAssistant, entry_id: str, installation_id: int, unknown: list[str]
) -> None:
    """Settings of this model the integration has no entry for: ask the owner to report them."""
    issue_id = f"unknown_settings_{entry_id}_{installation_id}"
    if unknown:
        _create(
            hass,
            issue_id,
            "unknown_settings",
            ir.IssueSeverity.WARNING,
            learn_more_url=NEW_MODEL_URL,
            registers=", ".join(sorted(set(unknown))),
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
