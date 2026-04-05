# Copyright (c) 2026 CaviarNine
# SPDX-License-Identifier: MIT OR Apache-2.0

from __future__ import annotations

import asyncio
import threading
import tkinter as tk
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from cantex_sdk import CantexAPIError, CantexSDK, InstrumentId, IntentTradingKeySigner, OperatorKeySigner
from cantex_sdk.batch_wallet_cli import WalletConfig, load_wallets


@dataclass(frozen=True)
class SwapRequest:
    sell_amount: Decimal
    sell_instrument: InstrumentId
    buy_instrument: InstrumentId


def build_swap_request(
    sell_amount: str,
    sell_instrument_id: str,
    sell_instrument_admin: str,
    buy_instrument_id: str,
    buy_instrument_admin: str,
) -> SwapRequest | None:
    raw_values = [
        sell_amount.strip(),
        sell_instrument_id.strip(),
        sell_instrument_admin.strip(),
        buy_instrument_id.strip(),
        buy_instrument_admin.strip(),
    ]
    if not any(raw_values):
        return None
    if not all(raw_values):
        raise ValueError("Swap 参数必须全部填写，或全部留空")

    return SwapRequest(
        sell_amount=Decimal(raw_values[0]),
        sell_instrument=InstrumentId(id=raw_values[1], admin=raw_values[2]),
        buy_instrument=InstrumentId(id=raw_values[3], admin=raw_values[4]),
    )


class BatchWalletGUI:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("Cantex 批量钱包 Swap 工具")
        self.root.geometry("1100x700")

        self.base_url = tk.StringVar(value="https://api.cantex.io")
        self.wallets_path = tk.StringVar()
        self.sell_amount = tk.StringVar()
        self.sell_instrument_id = tk.StringVar()
        self.sell_instrument_admin = tk.StringVar()
        self.buy_instrument_id = tk.StringVar()
        self.buy_instrument_admin = tk.StringVar()
        self.execute_swap = tk.BooleanVar(value=False)

        self._build_ui()

    def _build_ui(self) -> None:
        controls = ttk.Frame(self.root, padding=12)
        controls.pack(fill=tk.X)

        ttk.Label(controls, text="Base URL").grid(row=0, column=0, sticky="w")
        ttk.Entry(controls, textvariable=self.base_url, width=60).grid(row=0, column=1, sticky="ew", padx=8)

        ttk.Label(controls, text="Wallets JSON").grid(row=1, column=0, sticky="w")
        ttk.Entry(controls, textvariable=self.wallets_path, width=60).grid(row=1, column=1, sticky="ew", padx=8)
        ttk.Button(controls, text="浏览", command=self._pick_wallets_file).grid(row=1, column=2, padx=4)

        ttk.Label(controls, text="Sell Amount").grid(row=2, column=0, sticky="w")
        ttk.Entry(controls, textvariable=self.sell_amount, width=20).grid(row=2, column=1, sticky="w", padx=8)

        ttk.Label(controls, text="Sell Instrument ID").grid(row=3, column=0, sticky="w")
        ttk.Entry(controls, textvariable=self.sell_instrument_id, width=40).grid(row=3, column=1, sticky="w", padx=8)

        ttk.Label(controls, text="Sell Instrument Admin").grid(row=4, column=0, sticky="w")
        ttk.Entry(controls, textvariable=self.sell_instrument_admin, width=60).grid(row=4, column=1, sticky="ew", padx=8)

        ttk.Label(controls, text="Buy Instrument ID").grid(row=5, column=0, sticky="w")
        ttk.Entry(controls, textvariable=self.buy_instrument_id, width=40).grid(row=5, column=1, sticky="w", padx=8)

        ttk.Label(controls, text="Buy Instrument Admin").grid(row=6, column=0, sticky="w")
        ttk.Entry(controls, textvariable=self.buy_instrument_admin, width=60).grid(row=6, column=1, sticky="ew", padx=8)

        ttk.Checkbutton(
            controls,
            text="执行真实 Swap（危险操作）",
            variable=self.execute_swap,
        ).grid(row=7, column=1, sticky="w", padx=8, pady=4)

        button_frame = ttk.Frame(controls)
        button_frame.grid(row=8, column=1, sticky="w", padx=8, pady=8)
        ttk.Button(button_frame, text="查询余额", command=lambda: self._run_action("balance")).pack(side=tk.LEFT, padx=4)
        ttk.Button(button_frame, text="获取报价", command=lambda: self._run_action("quote")).pack(side=tk.LEFT, padx=4)
        ttk.Button(button_frame, text="批量 Swap", command=lambda: self._run_action("swap")).pack(side=tk.LEFT, padx=4)

        controls.columnconfigure(1, weight=1)

        self.log_text = tk.Text(self.root, wrap="word", font=("Courier New", 10))
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 12))

    def _pick_wallets_file(self) -> None:
        selected = filedialog.askopenfilename(
            title="选择 wallets.json",
            filetypes=[("JSON Files", "*.json"), ("All Files", "*.*")],
        )
        if selected:
            self.wallets_path.set(selected)

    def _append_log(self, line: str) -> None:
        self.log_text.insert(tk.END, f"{line}\n")
        self.log_text.see(tk.END)

    def _validate_inputs(self, action: str) -> tuple[list[WalletConfig], SwapRequest | None]:
        wallets_raw = self.wallets_path.get().strip()
        if not wallets_raw:
            raise ValueError("请先选择 wallets.json")

        wallets = load_wallets(Path(wallets_raw))
        swap_request = build_swap_request(
            self.sell_amount.get(),
            self.sell_instrument_id.get(),
            self.sell_instrument_admin.get(),
            self.buy_instrument_id.get(),
            self.buy_instrument_admin.get(),
        )

        if action in {"quote", "swap"} and swap_request is None:
            raise ValueError("报价/Swap 模式下必须填写完整的 Swap 参数")

        return wallets, swap_request

    def _run_action(self, action: str) -> None:
        try:
            wallets, swap_request = self._validate_inputs(action)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("参数错误", str(exc))
            return

        thread = threading.Thread(
            target=self._run_async_task,
            args=(action, wallets, swap_request),
            daemon=True,
        )
        thread.start()

    def _run_async_task(
        self,
        action: str,
        wallets: list[WalletConfig],
        swap_request: SwapRequest | None,
    ) -> None:
        asyncio.run(self._execute_action(action, wallets, swap_request))

    async def _execute_action(
        self,
        action: str,
        wallets: list[WalletConfig],
        swap_request: SwapRequest | None,
    ) -> None:
        self.root.after(0, self._append_log, f"开始执行: {action}，钱包数量: {len(wallets)}")

        for wallet in wallets:
            self.root.after(0, self._append_log, f"\n=== {wallet.name} ===")
            operator = OperatorKeySigner.from_hex(wallet.operator_key_hex)
            intent = IntentTradingKeySigner.from_hex(wallet.trading_key_hex)

            try:
                async with CantexSDK(operator, intent, base_url=self.base_url.get().strip()) as sdk:
                    await sdk.authenticate()
                    account_before = await sdk.get_account_info()
                    self.root.after(0, self._append_log, "余额（操作前）:")
                    for token in account_before.tokens:
                        self.root.after(
                            0,
                            self._append_log,
                            f"  {token.instrument_symbol:<8} unlocked={token.unlocked_amount} locked={token.locked_amount}",
                        )

                    if action in {"quote", "swap"} and swap_request is not None:
                        quote = await sdk.get_swap_quote(
                            sell_amount=swap_request.sell_amount,
                            sell_instrument=swap_request.sell_instrument,
                            buy_instrument=swap_request.buy_instrument,
                        )
                        self.root.after(
                            0,
                            self._append_log,
                            f"报价: {swap_request.sell_amount} {swap_request.sell_instrument.id} -> "
                            f"≈ {quote.returned_amount} {quote.returned.instrument.id} (price={quote.prices.trade})",
                        )

                        if action == "swap":
                            if not self.execute_swap.get():
                                self.root.after(0, self._append_log, "未执行真实 Swap（请勾选 '执行真实 Swap'）")
                            else:
                                result = await sdk.swap(
                                    sell_amount=swap_request.sell_amount,
                                    sell_instrument=swap_request.sell_instrument,
                                    buy_instrument=swap_request.buy_instrument,
                                )
                                self.root.after(0, self._append_log, f"Swap 已提交: {result}")

                    account_after = await sdk.get_account_info()
                    self.root.after(0, self._append_log, "余额（操作后）:")
                    for token in account_after.tokens:
                        self.root.after(
                            0,
                            self._append_log,
                            f"  {token.instrument_symbol:<8} unlocked={token.unlocked_amount} locked={token.locked_amount}",
                        )
            except CantexAPIError as exc:
                self.root.after(0, self._append_log, f"[API ERROR] {wallet.name}: {exc.status} {exc.body}")
            except Exception as exc:  # noqa: BLE001
                self.root.after(0, self._append_log, f"[ERROR] {wallet.name}: {exc}")

        self.root.after(0, self._append_log, "\n全部操作完成。")

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    app = BatchWalletGUI()
    app.run()


if __name__ == "__main__":
    main()
