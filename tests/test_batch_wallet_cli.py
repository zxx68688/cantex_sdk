# Copyright (c) 2026 CaviarNine
# SPDX-License-Identifier: MIT OR Apache-2.0

from __future__ import annotations

import argparse
import json
from decimal import Decimal

import pytest

from cantex_sdk.batch_wallet_cli import _build_run_config, load_wallets


def test_load_wallets_with_inline_keys(tmp_path):
    wallets_file = tmp_path / "wallets.json"
    wallets_file.write_text(
        json.dumps(
            [
                {
                    "name": "wallet-1",
                    "operator_key": "aa" * 32,
                    "trading_key": "bb" * 32,
                }
            ]
        ),
        encoding="utf-8",
    )

    wallets = load_wallets(wallets_file)
    assert len(wallets) == 1
    assert wallets[0].name == "wallet-1"


def test_load_wallets_with_env_keys(tmp_path, monkeypatch):
    monkeypatch.setenv("OP_HEX", "11" * 32)
    monkeypatch.setenv("TR_HEX", "22" * 32)
    wallets_file = tmp_path / "wallets.json"
    wallets_file.write_text(
        json.dumps(
            [
                {
                    "name": "wallet-1",
                    "operator_key_env": "OP_HEX",
                    "trading_key_env": "TR_HEX",
                }
            ]
        ),
        encoding="utf-8",
    )

    wallets = load_wallets(wallets_file)
    assert wallets[0].operator_key_hex == "11" * 32
    assert wallets[0].trading_key_hex == "22" * 32


def test_build_run_config_requires_all_swap_fields(tmp_path):
    wallets_file = tmp_path / "wallets.json"
    wallets_file.write_text("[]", encoding="utf-8")

    args = argparse.Namespace(
        wallets=wallets_file,
        base_url="https://api.cantex.io",
        sell_amount=Decimal("1"),
        sell_instrument_id="Amulet",
        sell_instrument_admin=None,
        buy_instrument_id="USDCx",
        buy_instrument_admin="usdc-rep::1220...",
        execute_swap=False,
    )

    with pytest.raises(ValueError, match="must provide all"):
        _build_run_config(args)
