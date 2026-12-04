# Repository instructions
## Scope
This public repository contains SettingCheck (existing PowerShell setup reporting) and SmartBouquetManager (independent Enigma2 application). Preserve SettingCheck. Read SmartBouquetManager/AGENTS.md for all work in that subtree. The root Makefile, Emulator/, tools/, .vscode/ and .devcontainer/ serve its development and tests.
## Workflow
Inspect git status, branches, existing code and CI before changing anything. Never overwrite user changes or commit private data. Use focused commits, tests and documented architectural decisions. Work locally in VS Code on macOS, build the IPK directly (no BitBake), validate packaging in CI and actual receiver behavior on VU+ Duo 4K. No release, receiver deployment or destructive changes without explicit approval.
SmartBouquetManager/enigma2plugin/ runs inside the receiver's GUI process: never install it on a receiver without explicit approval.
## Security
Never commit receiver backups, OSCam configuration, card identifiers, credentials, API tokens, real household network addresses or licensed source data. Review staged files and history before publication. Keep the public project independent of MediaStudio; integration is via a versioned API.
