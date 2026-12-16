/* ===========================================================================================
   draft_hk.js  --  the HOCKEY-specific part of the draft board.

   WHAT THIS FILE DOES
     Describes everything about hockey that draft_common.js can't know: where the logos live, which
     roster slot each position fills, which table header goes with which tab, and how the position tabs
     work. It defines the global window.SPORT, one helper table, and the global function filterPos().

   LOAD ORDER
     Loaded by hkdraft.html BEFORE draft_common.js.

   NOTES
     - The roster is C, LW, RW, LD, RD, G, G and four bench (BN) slots. A pick fills his own slot first,
       then a bench slot. (The same rule lives in Python: services.py assign_picks_to_slots_hk.)
     - No two-way players, so no FLEX slots.
     - Three header rows: the narrow All tab (Pos, Name, Team), skaters, and goalies.
   =========================================================================================== */

/**
 * HEAD_FOR_POS_HK -- which header row (by id in hkdraft.html) goes with each position tab.
 * Every skater tab shares the skater header; the G tab has the goalie header.
 */
const HEAD_FOR_POS_HK = {
    ALL: 'all-head',
    C: 'skater-head', LW: 'skater-head', RW: 'skater-head', LD: 'skater-head', RD: 'skater-head',
    G: 'goalie-head'
};

/**
 * window.SPORT -- hockey's settings. draft_common.js reads these properties:
 *
 *   logoDir, logoCode   the fictional-logo folder and file ending ("hockey", "hk")
 *   defaultSlot         the slot for an unlisted position ("BN")
 *   posToSlot           position code -> roster slot
 *   flexOnBonus         false: there are no two-way players in hockey
 *   labelFor            function(entry) -> the text shown in the roster slot
 *   findSlot            function(root, label) -> the empty slot element to fill, or null
 *   headFor             function(pos) -> the header row id for a tab (turns on the All layout)
 *   compactAll          true: the narrow All tab is packed to the left (like football)
 */
window.SPORT = {
    logoDir:     'hockey',
    logoCode:    'hk',
    defaultSlot: 'BN',
    posToSlot:   { 'C': 'C', 'LW': 'LW', 'RW': 'RW', 'LD': 'LD', 'RD': 'RD', 'G': 'G' },
    flexOnBonus: false,

    /**
     * PURPOSE:   The text for a drafted player in the roster panel: just the name from the pick.
     * CALLED BY: draft_common.js: applyPickToUI (through SPORT.labelFor).
     */
    labelFor: e => e.player,

    /**
     * PURPOSE:   Find the empty roster slot a hockey pick should fill: his own slot, then the bench.
     * ARGUMENTS: root  (Element) -- the team's roster block.
     *            label (string)  -- the pick's natural slot label.
     * CALLED BY: draft_common.js: applyPickToUI (through SPORT.findSlot).
     * RETURNS:   Element | null -- the empty slot, or null (the caller then takes ANY empty slot).
     */
    findSlot: (root, label) => openSlot(root, label) || openSlot(root, 'BN'),

    headFor: pos => HEAD_FOR_POS_HK[pos],
    compactAll: true,
};

/**
 * PURPOSE:   The position-tab buttons above the pool (All, C, LW, RW, LD, RD, G). Highlights the clicked
 *            button, shows only the matching rows, and lets applyColumns pick the right header row.
 * ARGUMENTS: btn (Element) -- the button that was clicked.
 *            pos (string)  -- its tab: "ALL", "C", "LW", "RW", "LD", "RD" or "G".
 * CALLED BY: onclick="filterPos(this,'C')" on the .btn-pos buttons in hkdraft.html; poolsearch.js.
 * RETURNS:   nothing.
 */
function filterPos(btn, pos) {
    document.querySelectorAll('.btn-pos').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    currentPos = pos;                                  // (a global defined in draft_common.js)
    document.querySelectorAll('#playerBody tr').forEach(row => {
        row.style.display = (pos === 'ALL' || row.dataset.pos === pos) ? '' : 'none';
    });
    applyColumns();                                    // (defined in draft_common.js)
}
