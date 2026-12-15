# GPD WIN Max 2 2025 HX 370 (G1619-05): linked charge hysteresis

BIOS v0.21 already offers the following values. This is the standard variant of this repository, not a vendor release. No new BIOS menu, NVRAM
write tool, updater changes, or modified image is included. The owner confirmed that charging behavior follows the BIOS selection on one target unit; the table below specifies intended thresholds, not a claim that every row or power-state combination was exercised.

| Stock BIOS option | Raw Setup mode | Stop  | Resume  |
|---|---:|---:|---:|
| Disable | 0 | Stock | Stock |
| 70% Mode | 8 | ≥70% | ≤65% |
| 80% Mode | 4 | ≥80% | ≤75% |
| 85% Mode | 2 | ≥85% | ≤80% |
| 90% Mode | 1 | ≥90% | ≤85% |

This variant uses the existing mode value rather than exposing an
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

**Offline tests do not establish field readiness.** An in-range but stale/falsely
reported SOC, ownership of EC state RAM, periodic reload on reboot,
Modern Standby and batteries at different temperatures require validation.
The patch cannot force a restart if stock firmware forbids charging.
No claim is made for updater acceptance, recovery, or hardware safety.

## BIOS連動版のバイナリ生成

上の linked_policy.py は検証のみです。既存ジェネレーターのオプション名と出力名は互換性のため変更していません。以下は原本とテストを照合したうえで、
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

**本プロジェクトの標準版であり、メーカー認定のファームウェアではありません。**
70% Modeで100%に達した試行では、USBの自動処理は純正BIOS用でした。
USBのECファイルは4モード版と照合済みですが、その自動処理では読み込まれないため、実験版の実機評価にはなりません。
以前の試行とは別に、対象実機1台でBIOS設定との連動動作が利用者から報告されています。復旧手順、長期運用、スリープ中を含む全条件は未検証です。

## USB起動からEC専用の更新を行う場合

**この手順の独立検証は、対象USBのスクリプト、ファイルのハッシュ、EFI Shellでのファイル一覧までです。利用者の動作報告とは別で、ここでは復旧まで確認していません。起動不能時の復旧手段がない日常使用機には書き込まないでください。**

- 純正USBの `startup.nsh` は `Flash.nsh` を呼び、純正のBIOS ROMを指定して再起動します。ECの `.bin` を置き換えてUSBから起動するだけでは、実験版は適用されません。
- EC専用スクリプトは `Max2-370_Release_Bios_V0.21\EC_V00.10\FEC64.NSH`。このフォルダにある `ifu.efi` と `AHN28S_EC_V00.10.bin` を使います。Windowsの `WinFlash.bat` もEC専用ではありません。

1. 純正ZIPと純正ECを別に保管します。検証用USB上では、生成した4モード版のコピーを上記フォルダの `AHN28S_EC_V00.10.bin` として用意し、置き換え後のファイルを `Get-FileHash -Algorithm SHA256` で確認します。上記の出力SHA-256と違う場合は中止します。
2. ACを接続し、USBからEFI Shellを起動します。カウントダウン中に画面の指示に従って Esc を押し、`startup.nsh` の自動実行を止めます。止められない場合は再試行せず中止します。
3. マッピング一覧で `USB(...)` と表示されたUSBの `fsN:` を選びます。番号は起動ごとに変わる場合があります。たとえば、今回確認した画面では `fs4:` でした。次に `cd \Max2-370_Release_Bios_V0.21\EC_V00.10`、`ls` の順に入力し、`FEC64.NSH`、`ifu.efi`、`AHN28S_EC_V00.10.bin` の3つを確認します。ここまでは書き込みません。
4. 実験として書き込む場合のみ、そのフォルダで `FEC64.NSH` を実行します。実行中は電源やUSBを抜かないでください。拒否やエラーが出たら画面を記録し、強制実行や再試行はしません。 `startup.nsh` や `Flash.nsh` を代わりに実行しないでください。

純正と実験版はバージョン表示が同じ `EC 0.10` です。再起動やバージョン表示だけでは、実験版が書き込まれた証拠にはなりません。
