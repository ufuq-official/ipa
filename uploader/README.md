# Ufuq IPA Uploader

Windows 10/11. No Python installation required on your computer. Uses official GitHub CLI and Windows PowerShell. No passwords or tokens are stored in this repository.

1. Download the repository ZIP from GitHub (Code > Download ZIP), extract it, then open `uploader`.
2. Review the PowerShell script. If Windows marks the downloaded script as blocked, right-click it > Properties > Unblock (only if you trust the downloaded code).
3. Double-click `Start-Ufuq-Uploader.cmd`, select one or more IPA files, and confirm authorized public distribution. You may also drag IPA files onto the launcher.
4. First use: install GitHub CLI if prompted and sign in through GitHub's own browser/device authorization screen. Use the account authorized for ufuq-official/ipa. Never send the login code to anyone.
5. The program uploads uniquely named assets to the existing `initial` release without overwriting assets. It requests the source synchronization workflow and opens the Actions page. A successful upload is not yet a successful catalog update: check the workflow's result.
6. Refresh the source in KSign/ESign after a successful run.

Source: https://raw.githubusercontent.com/ufuq-official/ipa/main/repo.json

For unknown apps, the server reads actual Info.plist metadata, chooses the largest suitable standalone icon, and preserves original pixels. If no icon can be decoded, it uses the existing icon or source icon. Assets.car-only icons are not extracted by this version. One catalog app per bundle ID; newest uploaded version becomes current. Exact same version/build variants share one catalog version; earlier assets are not deleted. No IPA binary is executed, modified or re-signed. No malware/safety certification is provided. Only upload files you are allowed to publicly redistribute.

The Windows launcher has not been end-to-end tested on the user's PC. If sync fails, inspect the Actions log and rerun the workflow after resolving the error.

## v1.2
Streams original IPA via Windows curl, avoiding temporary multi-GB copies and duplicate local hashing. Displays curl upload percentage, retries unverified uploads up to four attempts, checks server SHA-256 and size, skips verified duplicates across paginated assets, and continues after invalid archives. GitHub upload is not resumable; retries start from byte zero. Each file must be smaller than 2 GiB. Network speed is not guaranteed. Windows and live upload tests are still required. Only publish files you are authorized to distribute.

## v1.2.4
Reads every page of release assets in Windows PowerShell 5.1. Before, only the first 100 assets (sorted by name) were read: an upload whose name sorted after them looked unverified, was sent again, GitHub answered HTTP 422 (already_exists), and the catalog sync was not requested although the file was published. Re-running v1.2.4 on such a file reports it as already present and requests the sync. An unfinished earlier upload of the same file (state `starter`, same SHA-256 name and same size) is removed before the file is sent again, so an interrupted upload can be retried. A rejected upload now shows GitHub's reason next to the HTTP code.
