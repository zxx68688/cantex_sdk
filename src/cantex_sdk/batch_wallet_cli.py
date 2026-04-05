# Copyright (c) 2026 CaviarNine
# SPDX-License-Identifier: MIT OR Apache-2.0

from __future__ import annotations

import argparse
import asyncio
import json
import os
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from cantex_sdk import (
    CantexAPIError,
    CantexSDK,
    InstrumentId,
    IntentTradingKeySigner,
    OperatorKeySigner,
)


@dataclass(frozen=True)
class WalletConfig:
    name: str
    operator_key_hex: str
    trading_key_hex: str


@dataclass(frozen=True)
class RunConfig:
    wallets_path: Path
    base_url: str
    sell_amount: Decimal | None
    sell_instrument: InstrumentId | None
    buy_instrument: InstrumentId | None
    execute_swap: bool


def _read_json(path: Path) -> list[dict]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("Wallet config must be a JSON array")
    return raw


def _resolve_hex(entry: dict, key_name: str) -> str:
    direct = entry.get(key_name)
    if isinstance(direct, str) and direct:
        return direct

    env_name = entry.get(f"{key_name}_env")
    if isinstance(env_name, str) and env_name:
        env_value = os.environ.get(env_name)
        if env_value:
            return env_value
        raise ValueError(
            f"Environment variable '{env_name}' not set for {key_name}",
        )

    raise ValueError(
        f"Wallet entry needs '{key_name}' or '{key_name}_env'",
    )


def load_wallets(path: Path) -> list[WalletConfig]:
    wallets: list[WalletConfig] = []
    for index, entry in enumerate(_read_json(path)):
        if not isinstance(entry, dict):
            raise ValueError(f"Wallet entry at index {index} must be an object")

        name = entry.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError(f"Wallet entry at index {index} missing 'name'")

        operator_key_hex = _resolve_hex(entry, "operator_key")
        trading_key_hex = _resolve_hex(entry, "trading_key")
        wallets.append(
            WalletConfig(
                name=name,
                operator_key_hex=operator_key_hex,
                trading_key_hex=trading_key_hex,
            )
        )

    if not wallets:
        raise ValueError("Wallet config is empty")
    return wallets


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Batch wallet tool for querying balances and running swaps with "
            "the Cantex SDK"
        )
    )
    parser.add_argument(
        "--wallets",
        required=True,
        type=Path,
        help="Path to wallets JSON file",
    )
    parser.add_argument(
        "--base-url",
        default=os.environ.get("CANTEX_BASE_URL", "https://api.cantex.io"),
        help="Cantex API base URL",
    )
    parser.add_argument(
        "--sell-amount",
        type=Decimal,
        help="Sell amount used for quote/swap (required for quote/swap)",
    )
    parser.add_argument("--sell-instrument-id", help="Instrument ID to sell")
    parser.add_argument(
        "--sell-instrument-admin",
        help="Instrument admin party for sell token",
    )
    parser.add_argument("--buy-instrument-id", help="Instrument ID to buy")
    parser.add_argument(
        "--buy-instrument-admin",
        help="Instrument admin party for buy token",
    )
    parser.add_argument(
        "--execute-swap",
        action="store_true",
        help="Actually execute swaps. Without this flag, only quote and balances are shown.",
    )
    return parser


def _build_run_config(args: argparse.Namespace) -> RunConfig:
    has_swap_fields = all(
        [
            args.sell_amount is not None,
            args.sell_instrument_id,
            args.sell_instrument_admin,
            args.buy_instrument_id,
            args.buy_instrument_admin,
        ]
    )
    has_any_swap_field = any(
        [
            args.sell_amount is not None,
            args.sell_instrument_id,
            args.sell_instrument_admin,
            args.buy_instrument_id,
            args.buy_instrument_admin,
        ]
    )

    if has_any_swap_field and not has_swap_fields:
        raise ValueError(
            "To perform quote/swap, you must provide all sell/buy instrument fields "
            "and --sell-amount",
        )

    sell_instrument = None
    buy_instrument = None
    if has_swap_fields:
        sell_instrument = InstrumentId(
            id=args.sell_instrument_id,
            admin=args.sell_instrument_admin,
        )
        buy_instrument = InstrumentId(
            id=args.buy_instrument_id,
            admin=args.buy_instrument_admin,
        )

    return RunConfig(
        wallets_path=args.wallets,
        base_url=args.base_url,
        sell_amount=args.sell_amount,
        sell_instrument=sell_instrument,
        buy_instrument=buy_instrument,
        execute_swap=args.execute_swap,
    )


async def _run_wallet(wallet: WalletConfig, config: RunConfig) -> None:
    print(f"\n=== Wallet: {wallet.name} ===")
    operator = OperatorKeySigner.from_hex(wallet.operator_key_hex)
    intent = IntentTradingKeySigner.from_hex(wallet.trading_key_hex)

    async with CantexSDK(operator, intent, base_url=config.base_url) as sdk:
        await sdk.authenticate()

        before_info = await sdk.get_account_info()
        print("Balances before:")
        for token in before_info.tokens:
            print(
                f"  - {token.instrument_symbol} ({token.instrument.id}): "
                f"unlocked={token.unlocked_amount} locked={token.locked_amount}",
            )

        if config.sell_instrument and config.buy_instrument and config.sell_amount:
            quote = await sdk.get_swap_quote(
                sell_amount=config.sell_amount,
                sell_instrument=config.sell_instrument,
                buy_instrument=config.buy_instrument,
            )
            print(
                "Quote: "
                f"sell={config.sell_amount} {config.sell_instrument.id} -> "
                f"buy≈{quote.returned_amount} {quote.returned.instrument.id}, "
                f"trade_price={quote.prices.trade}",
            )

            if config.execute_swap:
                swap_result = await sdk.swap(
                    sell_amount=config.sell_amount,
                    sell_instrument=config.sell_instrument,
                    buy_instrument=config.buy_instrument,
                )
                print(f"Swap submitted: {swap_result}")
            else:
                print("Swap not executed (dry-run mode). Use --execute-swap to execute.")

        after_info = await sdk.get_account_info()
        print("Balances after:")
        for token in after_info.tokens:
            print(
                f"  - {token.instrument_symbol} ({token.instrument.id}): "
                f"unlocked={token.unlocked_amount} locked={token.locked_amount}",
            )


async def run_batch(config: RunConfig) -> None:
    wallets = load_wallets(config.wallets_path)
    print(
        f"Loaded {len(wallets)} wallet(s) from {config.wallets_path}. "
        f"Base URL: {config.base_url}",
    )

    for wallet in wallets:
        try:
            await _run_wallet(wallet, config)
        except CantexAPIError as exc:
            print(f"[ERROR] Wallet '{wallet.name}' API error {exc.status}: {exc.body}")
        except Exception as exc:  # noqa: BLE001
            print(f"[ERROR] Wallet '{wallet.name}' failed: {exc}")


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    try:
        config = _build_run_config(args)
        asyncio.run(run_batch(config))
    except Exception as exc:  # noqa: BLE001
        parser.exit(status=1, message=f"Error: {exc}\n")


if __name__ == "__main__":
    main()
