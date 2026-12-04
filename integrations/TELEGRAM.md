# Ufuq Telegram Manager v1.3

Start START-UFUQ-TELEGRAM.cmd at the root of the extracted repository. Do not run as administrator or launch the old private settings installer. Existing local credentials and session are reused; the manager reads UTF-8, UTF-8 with BOM, and UTF-16 with BOM. If invalid, it opens the local API setup window. Do not share API hash, login codes, session files or credentials.json. They are stored in your Windows user profile; they are not encrypted by this program.

The window shows four stages: GitHub access, local API settings, Telegram login, and channel authorization. Confirm YES only for files and artwork you may publicly redistribute. The manager scans the latest 200 posts of your own @ofuq_ipa channel every five minutes while running. Only #publish posts are imported; no other channels are enabled. The worker stops with Ctrl+C; do not start multiple copies. Album artwork is associated only with a single identifiable IPA and suitable image. Separate images are not matched. Uploads are public; check GitHub Actions for catalog update results. Old versions and ambiguous variants are handled by the catalog workflow. No IPA is executed or modified.

The tests use synthetic credentials and a synthetic IPA; no live login or real publishing is performed by tests. Windows startup, Telegram login and real upload still need a local trial.
