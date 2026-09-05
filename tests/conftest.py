"""Shared test fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES_DIR


@pytest.fixture
def legacy_xml_2017_09() -> bytes:
    """Real legacy-source response for Sep 2017 (www.hmrc.gov.uk archive)."""
    return (FIXTURES_DIR / "exrates-monthly-0917.xml").read_bytes()


@pytest.fixture
def api_xml_2026_06() -> bytes:
    """Real trade-tariff API response for Jun 2026."""
    return (FIXTURES_DIR / "monthly_xml_2026-6.xml").read_bytes()
