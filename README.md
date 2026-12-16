# baseballworld
Flask Application


To Run, go to the Flask Directory

**Create Python Environment**
python3 -m venv .venv

**Activate**
.venv\Scripts\activate

**Install Requirements**
pip install -r requirements.txt

**Run the App**
flask run

**Deactivate the Python Environment**
deactivate

---

## Hockey

Hockey works like the other three sports (setup page at `/hockey`, then confirm, then the live draft board).

**Data files** (links live at the top of `services.py`):
- `input_file_hockey_skaters` → `alltimeskaters.json` (every skater; `Position` is C, LW, RW, LD or RD)
- `input_file_hockey_goalies` → `alltimegoalies.json` (goalies; blank rows with no `ID` are skipped automatically)

Both files use `TM` for the player's team logo (`Logos/hockey/<TM>.png`), `Salary` for the cap, and `tier` for AI targeting.

**Roster (11 slots):** C, LW, RW, LD, RD, G, G (the extra goalie, like baseball's second catcher), and 4 bench (BN) slots that take anybody. Change it in `HK_ROSTER_SLOTS` (services.py).

**Fictional team names/logos:** the 32 hockey names are in `get_team_names` (services.py). Logos go in `Logos/fictional/hockey/<TeamName>_hk.png` (same pattern as `_bb` / `_bk` / `_fb`).

**Where the hockey pieces live:**
- `services.py` section 10 (pool, save/load, slot matching)
- `ai.py` HOCKEY section at the bottom (`AI_FOCUS_TABLE_HK` = AI personalities; `HockeyCapChecker` = cap math that plans for every team competing for the cheap players)
- `routes.py` HOCKEY routes + `make_ai_pick_hk` / `run_ai_picks_hk`
- `exports.py` HOCKEY section at the bottom (Excel + HTML report)
- `templates/hockey.html`, `hk_confirm.html`, `hkdraft.html`; `static/draft_hk.js`, `static/hkstyle.css`, `.theme-hockey` in `static/themes.css`
- Pictures: `static/hockey.jpg` (home card), `static/hk_back.jpg` (setup/confirm background), `static/ice.jpg` (draft board). Swap in your own with the same file names.
