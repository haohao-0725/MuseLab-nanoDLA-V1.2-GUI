# nanoDLA Studio

nanoDLA Studio 是給 Windows 使用的 8-channel 即時邏輯分析儀檢視器。它以
`sigrok-cli` 的 `fx2lafw` driver 擷取 nanoDLA / 相容裝置，介面只關注邏輯訊號，
不綁定 Arduino、COM port 或特定 MCU。

![nanoDLA Studio interface](docs/nanodla-studio.png)

## 快速開始

1. 依照 [`drivers/README.md`](drivers/README.md) 安裝 WinUSB driver。
2. 將 nanoDLA 直接接到電腦 USB port，並把待測電路與 nanoDLA **共地**。
3. 開啟 `dist\nanoDLA Studio\nanoDLA Studio.exe`。
4. 等待右上角狀態顯示 `CONNECTED`。
5. 在左側勾選要顯示的 `D0–D7`，點色塊可自訂顏色。
6. 設定時間窗與 GUI 目標更新率。
7. 若要記錄資料，勾選 `Record raw CSV`。
8. 按 `READING OFF`；若已勾選記錄，先選擇 CSV 路徑，再開始讀取。

> 24 MS/s 的取樣間隔為 41.67 ns。畫面更新率是 GUI 的目標值，不是邏輯分析儀
> 的取樣率；實際更新率仍會受時間窗、啟用 channel 數、USB 與電腦效能限制。

## 介面功能

- 上方只顯示邏輯分析儀連線狀態。
- `D0–D7` 可個別啟用與選色。
- 時間窗可設為 `10 µs–100 ms`。
- GUI 目標更新率可設為 `0.5–60 Hz`。
- 單一 ON/OFF 按鈕控制是否讀取資料。
- 每個可解析的週期訊號會以放大字體顯示 frequency 與 duty cycle。
- 可從開始讀取到停止期間，將 raw sample 保存為單一 CSV session。
- 設定會保存到目前 Windows 使用者的應用程式設定中。

## GUI 更新率

`GUI target refresh` 是「最多希望多久更新一次畫面」，不是邏輯分析儀取樣率。
取樣率固定為 24 MS/s。實際 fps 仍受以下項目限制：

- 每幀都要啟動一次 `sigrok-cli` 並完成一筆 USB acquisition。
- 時間窗越長，單幀 sample 越多。
- 啟用 raw CSV 時，磁碟寫入速度也會成為限制。

v1.1 起改用 fx2lafw packed binary 擷取，不再先產生文字 CSV 才解析。本機以
`D0,D1`、5 ms 視窗測試，平均約 10–11 fps；不同電腦與 USB 環境會不同。即使
target 設為 60 Hz，程式也不會偽造額外 frame，footer 會顯示真正量到的 fps。

## CSV session recording

勾選 `Record raw CSV` 後，按下開始讀取時會跳出檔案選擇視窗。程式會持續追加
資料，直到再次按下 ON/OFF 停止；停止時會先把佇列寫完並安全關檔。

CSV 欄位：

```text
frame,session_time_s,sample_time_s,D0,D1,...
```

- `frame`：USB acquisition frame 編號。
- `session_time_s`：相對於本次記錄開始的時間，保留 frame 之間的實際間隔。
- `sample_time_s`：該 frame 內的 sample 時間。
- 後續欄位：開始讀取時勾選的 channel raw 0/1。

raw CSV 很大。24 MS/s 代表每個 channel 每毫秒有 24,000 samples；長時間記錄前
請確認磁碟空間。啟用記錄也可能降低實際 GUI fps。

## 使用限制

- 目前擷取 backend 是 `fx2lafw`，適用 nanoDLA 與 sigrok 可辨識的相容 FX2
  8-channel 邏輯分析儀；它不是所有品牌邏輯分析儀的通用 driver。
- 程式目前固定使用 24 MS/s。
- 若時間窗很長、channel 很多或訊號切換非常快，GUI 實際更新率可能低於設定值。
- 同一時間只能有一個程式佔用裝置。使用 nanoDLA Studio 前請關閉 PulseView。
- 每個 frame 是獨立的 USB capture；CSV 以 `session_time_s` 明確保留 frame 間隙，
  不會把間隙偽裝成連續 24 MS/s 資料。
- 24 MHz、8-channel 已接近 FX2/USB 2.0 的頻寬上限。請避免 USB hub，並使用品質
  良好的 USB 線。
- 這是數位邏輯檢視器，不會量測類比電壓、rise time、ringing 或 overshoot。

## 專案結構

```text
src/nanodla/              Python 原始碼
tests/                    自動測試
assets/                   圖示
drivers/                  Zadig 與 WinUSB 安裝說明
runtime/sigrok-cli/       隨程式使用的 sigrok-cli runtime
scripts/build.ps1         建立虛擬環境、測試與打包
dist/nanoDLA Studio/      可直接交付的新使用者版本
```

## 從原始碼執行

```powershell
cd Z:\VScode\nanoDLA
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

## 建立 EXE

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build.ps1
```

建置腳本會先執行測試，再以 PyInstaller 建立 one-folder 版本。完成後請交付整個
`dist\nanoDLA Studio\` 資料夾，不要只複製單一 EXE，因為 Qt 與 sigrok runtime
位於同一資料夾內。

## 第三方元件

授權與來源請見 [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)。若要公開再散佈
此程式，請一併保留該檔、`runtime/sigrok-cli/COPYING` 與 `drivers/COPYING`。
