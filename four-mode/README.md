# GPD WIN Max 2 2025 HX 370 (G1619-05): linked charge hysteresis

BIOS v0.21 already offers the following values. No new BIOS menu, NVRAM
write tool, updater changes, or modified image is included.

| Stock BIOS option | Raw Setup mode | Stop in prototype | Resume in prototype |
|---|---:|---:|---:|
| Disable | 0 | Stock | Stock |
| 70% Mode | 8 | ≥70% | ≤65% |
| 80% Mode | 4 | ≥80% | ≤75% |
| 85% Mode | 2 | ≥85% | ≤80% |
| 90% Mode | 1 | ≥90% | ≤85% |

This prototype uses the existing mode value rather than exposing an
arbitrary new BIOS percentage. It only suppresses the charge-current request;
when the gate opens, original EC charging permission and current still apply.

## Static evidence

- Vendor ROM SHA-256:
  `f0f03a0e2a7843a3643adcddb474676989c35cc1fe4d203c091c3c2f5d87e3e6`.
- Setup PE32 body GUID 899407d7-99fe-43d8-9a21-79ec328cac21. The HII
  `Battery Charging Mode` OneOf is at extracted PE file offset 0x1A587,
  question 0x000C, VarStore 0xF101 / `Setup` / field offset 0xA3.
  Values are sequential IFR options `00,08,04,02,01`, not percentages.
  `menu_probe.py` parses these from the extracted, unmodified Setup body.
- The EC's static checks in the banked 0x106C9–0x1071E and
  0x10985–0x109D7 paths compare XRAM 0x049B bits to separate hardcoded
  percent cutoffs with the same mode-to-level mapping. This independently
  supports using the existing modes. The exact host-to-EC write and
  on-device timing of propagation have not been verified here.

## Offline reproduction

    python linked_policy.py "Max2-370-BIOS-V0.21.zip"

Substitute the path to the official ZIP or original EC binary on your computer.
This checks the known source hash and executes the two stock/experimental
command paths in a narrow 8051 interpreter. Invalid or non-opt-in mode and
invalid SOC leave stock command semantics unchanged. Hysteresis state is
volatile; after the cold-start hook it begins on the inhibited side.
The simulation does not emit a firmware image or modify any equipment.

**Do not flash or infer field readiness.** An in-range but stale/falsely
reported SOC, ownership of EC state RAM, periodic reload on reboot,
Modern Standby and batteries at different temperatures require validation.
The patch cannot force a restart if stock firmware forbids charging.
No claim is made for updater acceptance, recovery, or hardware safety.

## 実験用バイナリの生成（実機未検証）

上の linked_policy.py は検証のみです。以下は原本とテストを照合したうえで、
コマンドを実行したフォルダにEC候補を新規作成します。原本ZIPは変更しません。BIOSのROMやアップデーターは変更しません。
対象は WIN Max 2 (2025) HX 370 / G1619-05 / BIOS v0.21 / EC 0.10 のみ。

```powershell
py -3 generate_linked_ec.py "Max2-370-BIOS-V0.21.zip" --experimental
```

出力: AHN28S_EC_V00.10_4MODE_LAB_UNVERIFIED.bin (126,976 bytes)
SHA-256: 0a4db8429d1a6a23bd41ea05490f2b0ce57df66020403adbf557c168cfd6d1fe

原本ZIP内のBIOS ROMとECの両方をSHA-256で照合し、変更領域と命令を検証します。
既存出力は上書きしません。49,632件の充電経路テスト、156件の非対象経路テスト、
初期化フックの単体テストを通過。純正や生成済みファームウェアは同梱していません。

**出力は書き込み可能と確認された製品用ファームウェアではありません。**
100%まで充電した際に提示されたファイルは純正ECと一致しました。
実験版が実機で充電を止められることの確認にはなっていません。
アップデーターの受理、実機でのモード反映、充電停止、復旧を確認するまで
日常使用機に書き込まないでください。
