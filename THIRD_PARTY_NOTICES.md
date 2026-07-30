# Third-party notices

本專案使用或隨附下列第三方元件。此文件不是法律意見；公開再散佈前，發布者仍應
自行確認完整授權義務。

## sigrok-cli / libsigrok / fx2lafw firmware

- Project: sigrok
- Upstream: https://sigrok.org/
- Source and downloads: https://sigrok.org/wiki/Downloads
- Bundled build: `sigrok-cli 0.8.0-git-f44dd91`
- Bundled libsigrok runtime: `0.6.0-git-883c2ac`
- SHA-256: `700FAA80562807DDD54D2A7C7B041144642C9037C7D6928462C025A7387E97A7`
- License text: `runtime/sigrok-cli/COPYING`

此專案未修改隨附的 Windows binary。若要將此 portable bundle 公開提供給第三方，
發布者必須另外完成 GPL 對應原始碼／書面提供等義務；僅保留下載連結不一定足夠。

## Zadig

- Project: Zadig 2.9
- Upstream: https://zadig.akeo.ie/
- Source: https://github.com/pbatard/libwdi
- License: GNU GPL version 3 or later
- SHA-256: `4B7C58696B7A809525F6ABCEA9B3E9C1BF91518EBDC0D19AF31E219654074342`
- License text: `drivers/COPYING`

隨附檔應具有 `Akeo Consulting` 的有效數位簽章。Zadig 是用來將裝置綁定至
Windows 內建 WinUSB 的工具，不是 nanoDLA 專屬 driver。

## PySide6 / Qt for Python

- Project: Qt for Python
- Upstream: https://doc.qt.io/qtforpython-6/
- License options include LGPLv3/GPLv3/commercial, subject to Qt terms.

## NumPy

- Project: NumPy
- Upstream: https://numpy.org/
- License: BSD-3-Clause

## PyInstaller

- Project: PyInstaller
- Upstream: https://pyinstaller.org/
- PyInstaller is used only for packaging; see its bootloader exception and license terms.
