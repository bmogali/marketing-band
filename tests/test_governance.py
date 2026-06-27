from __future__ import annotations

import pytest

from marketing_band.band.governance import (
    Capability,
    PermissionDenied,
    PolicyEngine,
    Principal,
    Role,
)


def test_human_is_root_authority():
    human = Principal.root_human("human:a")
    assert all(human.can(c) for c in Capability)


def test_orchestrator_carries_authority_but_role_bounds_capabilities():
    human = Principal.root_human("human:a")
    orch = human.delegate("agent:orch", Role.ORCHESTRATOR)
    # Carries full authority downstream...
    assert orch.authority == frozenset(Capability)
    # ...but can itself only orchestrate / write memory.
    assert orch.can(Capability.ORCHESTRATE)
    assert not orch.can(Capability.REVIEW_LEGAL)


def test_delegation_grants_role_capability_to_reviewer():
    human = Principal.root_human("human:a")
    orch = human.delegate("agent:orch", Role.ORCHESTRATOR)
    legal = orch.delegate("agent:legal", Role.LEGAL_REVIEWER)
    assert legal.can(Capability.REVIEW_LEGAL)
    assert legal.delegated_by == "agent:orch"


def test_restricted_delegation_strips_publish():
    human = Principal.root_human("human:a")
    # Human only delegates brand-review authority downstream.
    orch = human.delegate("agent:orch", Role.ORCHESTRATOR,
                          restrict={Capability.REVIEW_BRAND})
    publisher = orch.delegate("agent:pub", Role.PUBLISHER)
    assert not publisher.can(Capability.PUBLISH)


def test_policy_engine_enforces_and_audits():
    engine = PolicyEngine()
    human = Principal.root_human("human:a")
    publisher = human.delegate("agent:pub", Role.PUBLISHER)
    engine.enforce(publisher, Capability.PUBLISH, action="publish")

    weak = human.delegate("agent:o", Role.ORCHESTRATOR,
                          restrict={Capability.ORCHESTRATE}).delegate(
        "agent:pub2", Role.PUBLISHER)
    with pytest.raises(PermissionDenied):
        engine.enforce(weak, Capability.PUBLISH, action="publish")

    # Both the allowed and denied attempts are recorded.
    actions = [(e.actor, e.capability, e.allowed) for e in engine.audit.entries]
    assert ("agent:pub", "publish", True) in actions
    assert ("agent:pub2", "publish", False) in actions
