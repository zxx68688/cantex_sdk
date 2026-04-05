# Copyright (c) 2026 CaviarNine
# SPDX-License-Identifier: MIT OR Apache-2.0

from __future__ import annotations

from decimal import Decimal

import pytest

from cantex_sdk.batch_wallet_gui import build_swap_request


def test_build_swap_request_empty_returns_none():
    assert build_swap_request("", "", "", "", "") is None


def test_build_swap_request_partial_raises():
    with pytest.raises(ValueError, match="必须全部填写"):
        build_swap_request("1", "Amulet", "", "USDCx", "admin")


def test_build_swap_request_full():
    req = build_swap_request("1.5", "Amulet", "DSO::1220", "USDCx", "usdc-rep::1220")
    assert req is not None
    assert req.sell_amount == Decimal("1.5")
    assert req.sell_instrument.id == "Amulet"
    assert req.buy_instrument.id == "USDCx"
