# nanoDLA Windows driver 安裝

nanoDLA Studio 透過 WinUSB 存取邏輯分析儀。Zadig 是 driver 綁定工具；它會把
Windows 內建的 WinUSB 指派給指定 USB 裝置。

## 安裝步驟

1. 將 nanoDLA 插入電腦。
2. 以系統管理員身分開啟 `Zadig-2.9.exe`。
3. 選擇 `Options > List All Devices`。
4. 在上方裝置清單選擇 `fx2lafw`。
5. **確認 USB ID 是 `1D50:608C`**，避免改到鍵盤、滑鼠或其他 USB 裝置。
6. 右側目標 driver 選擇 `WinUSB`。
7. 按 `Install Driver` 或 `Replace Driver`，等待完成。
8. 關閉 Zadig，重新插拔 nanoDLA，再開啟 nanoDLA Studio。

## 驗證

開啟 nanoDLA Studio 後，右上角應在數秒內變成 `CONNECTED`。

如果仍顯示 `DISCONNECTED`：

- 關閉 PulseView 或其他可能正在使用邏輯分析儀的程式。
- 確認 Zadig 選到的是 `1D50:608C` 且 driver 為 `WinUSB`。
- 改用電腦本體的 USB port，不要經過 hub。
- 更換品質良好的 USB 線。
- 某些 FX2 裝置在 firmware 重新列舉後，或更換實體 USB port 後，可能需要再次
  指派 WinUSB；這是可能情況，不代表每台 nanoDLA 都一定需要做兩次。

## 安全提醒

Zadig 能更改任何 USB 裝置的 driver。請務必核對 `1D50:608C`，不要對鍵盤、滑鼠、
儲存裝置或其他不相關硬體執行安裝。

## 來源

- nanoDLA 官方說明：https://github.com/wuxx/nanoDLA
- sigrok Windows driver 說明：https://sigrok.org/wiki/Windows
- Zadig 官方網站：https://zadig.akeo.ie/
