from __future__ import annotations

from marketing_band.band.memory import (
    SCOPE_BRAND,
    SCOPE_CLAIMS,
    SCOPE_COMPLIANCE,
    SharedMemory,
)
from marketing_band.channels import assemble
from marketing_band.models import Channel


def test_seed_loads_all_scopes():
    mem = SharedMemory()
    mem.seed_from_knowledge()
    for scope in (SCOPE_BRAND, SCOPE_COMPLIANCE, SCOPE_CLAIMS):
        entries = mem.query(scope=scope)
        assert entries and entries[0].content


def test_query_by_text_and_scope():
    mem = SharedMemory()
    mem.seed_from_knowledge()
    hits = mem.query(scope=SCOPE_COMPLIANCE, text="guarantee")
    assert hits, "compliance rules should mention guarantees"


def test_supersede_and_archive():
    mem = SharedMemory()
    e = mem.store("campaign:x", "draft", "v0")
    new = mem.supersede(e.id, "v1")
    assert mem.get(e.id).archived
    assert mem.get(e.id).superseded_by == new.id
    assert len(mem.query(scope="campaign:x")) == 1  # archived hidden by default


def test_channel_assembly_respects_limits_and_disclosures():
    long_body = "InsightFlow helps teams. " * 30
    content = assemble(
        channel=Channel.TWITTER, headline="ignored on twitter", body=long_body,
        call_to_action="Try it", hashtags=["#ai"],
        disclosures=["Results may vary."])
    assert content.headline is None          # twitter has no headline
    assert content.hashtags == ["#ai"]       # hashtags supported
    assert not content.within_limit          # exceeds 280
    assert "trim" in content.notes


def test_email_uses_footer_disclosures():
    content = assemble(
        channel=Channel.EMAIL, headline="Hi", body="Short body",
        call_to_action="Buy", hashtags=["#x"], disclosures=["Disc."])
    assert content.headline == "Hi"
    assert content.hashtags == []            # email: no hashtags
    assert "Disc." in content.body or "Disc." in "".join(content.disclosures)
    assert content.within_limit
