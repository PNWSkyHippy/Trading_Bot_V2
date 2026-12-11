# Astral Drift encrypted-file administration

Double-click `start_astral_admin.bat` in this folder. It launches the local desktop editor using the repository's Python environment. Node.js must be available on PATH; no additional Python or Node packages are required.

## Edit a player save

1. Enter the save's passphrase, then choose **Open & decrypt** and select its exported encrypted JSON file.
2. Edit the displayed JSON. For testing, `player.score`, `player.credits`, `player.xp`, `player.level`, and inventory quantities are available. Keep values within the game's supported bounds. Map checkpoints must refer to a valid segment in the selected map.
3. Choose **Save encrypted as…** to keep the original, or **Save encrypted** to overwrite it. Overwrites first create a timestamped backup of the previous encrypted file.
4. Import the resulting file through the game's Load Game menu. Use the passphrase currently shown in the editor when loading it. Changing that entry before saving changes the saved file's passphrase.

Invalid JSON or unsupported save values produce an error before the destination is written. Files remain encrypted on disk; decrypted text is displayed in the editor's memory. The utility edits exported files, not the browser's existing local save slots.

## Change the map sequence

Open `data/campaign.json` with **Open & decrypt**. A save passphrase is unnecessary for this file. Change the order of the `tunnels` array while retaining all 30 valid map entries, then save. The utility validates the configuration, encrypts it, and signs it using this installation's private administration key. Reload the game to read the updated sequence.

The key is stored outside the repository and served game folder:

`%LOCALAPPDATA%\AstralDrift\keys\campaign-signing.json`

Keep a private backup of that key if you want to administer the same game build on another computer. Do not publish it or put it in the game directory. The utility refuses to sign with a key that does not match the current game's public verification material. Losing the private key prevents re-signing for this build; it does not prevent reading the existing map sequence.

Running `generate_campaign_maps.js` regenerates the maps and restores the default sequence. Preserve your custom encrypted sequence before running that generator.

Use `node generate_campaign_maps.js --maps-only` to regenerate the thirty map files while preserving your encrypted map order and current signing trust. Regenerating changes map content, so use a separate test campaign when checking edited or regenerated maps against older checkpoints.

## Protection and scope

Player payloads use passphrase-derived AES-256-GCM encryption with authentication, which rejects a wrong passphrase or modified encrypted content. Save slot names and timestamps remain visible so the menu can list locked saves. The passphrase is passed to the local encryption helper through standard input, never as a command-line argument.

The map sequence also has an ECDSA signature. Its map-reading key is intentionally bundled with the game so the browser can load it; the private signing key stays outside the game folder. This detects edited campaign files in the normal game build. A person who changes the game's own JavaScript can change its verification behavior. Administration is deliberately authorized to create new valid files after edits.

Browsers that support local file handles and IndexedDB can retain a selected file link with its browser save slot. Loading that slot reconnects the handle; checkpoint writes still require the browser's existing write permission. Use manual Save to renew permission if needed. **Open local save file & connect autosaves** explicitly selects an existing file and requests write access. Ordinary file uploads and pasted saves load without reusing an older file link; use Save As to connect their destination. If local handle storage is unavailable, file links last for the current session only.
