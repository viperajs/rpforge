# Platforms: which game a build is for

One build = one platform. **Code picks it, the model never guesses.** The platform decides
which files go into the prompt and which checks run on the answer.

| Platform | Game | Prompt files | Checks |
|---|---|---|---|
| `gta5-fivem` (default) | GTA V | `ai/prompts/*`, `backend/script_prompt.py` | `script_validator.py`, `verify_pipeline.py` |
| `gta6-sixm` (off) | GTA VI | `ai/platforms/gta6-sixm/*` | `sixm_check.py` |

`platforms.json` is the list, `backend/platforms.py` reads it. A model call gets files of one
platform only. To add a platform: a new entry, a new folder, its own check module.
