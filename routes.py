from flask import Blueprint, render_template, request, abort, redirect, url_for, send_file, Response, has_request_context
from .ai import ai_select_bb, ai_select_bk, ai_select_fb, parse_salary, to_float, open_position_lottery_bk, make_cap_checker
from .ai import ai_select_hk, open_position_lottery_hk, can_fill_hk, make_cap_checker_hk
from .services import (
    load_baseball,
    load_basketball,
    load_football,
    load_hitters_json,
    load_pitchers_json,
    load_basketball_json,
    load_basketball_defense_json,
    load_football_passing_json,
    load_football_rushing_json,
    load_football_receiving_json,
    load_football_def_ol_json,
    load_football_special_json,
    initial_save_baseball_json,
    initial_save_baseball_meta_json,
    initial_save_baseball_log_json,
    initial_save_basketball_json,
    initial_save_basketball_meta_json,
    initial_save_basketball_log_json,
    initial_save_football_json,
    initial_save_football_meta_json,
    initial_save_football_log_json,
    get_saved_baseball_drafts,
    load_saved_baseball_draft,
    get_saved_basketball_drafts,
    load_saved_basketball_draft,
    get_saved_football_drafts,
    load_saved_football_draft,
    get_team_names,
    get_next_team_id,
    get_team_by_id,
    load_baseball_meta,
    save_baseball_meta,
    load_basketball_meta,
    save_basketball_meta,
    load_football_meta,
    save_football_meta,
    append_to_log,
    assign_picks_to_slots_bb,
    assign_picks_to_slots_bk,
    assign_picks_to_slots_fb,
    delete_saved_draft,
    twin_map_for,
    twin_report,
    duplicate_id_report,
    add_twins,
    load_hockey,
    load_hockey_skaters_json,
    load_hockey_goalies_json,
    initial_save_hockey_json,
    initial_save_hockey_meta_json,
    initial_save_hockey_log_json,
    get_saved_hockey_drafts,
    load_saved_hockey_draft,
    load_hockey_meta,
    save_hockey_meta,
    assign_picks_to_slots_hk,
    HK_ROSTER_SLOTS,
)
from .exports import (
    build_bb_workbook, build_bk_workbook, build_fb_workbook,
    build_log_text, build_bb_report_context, build_bk_report_context, build_fb_report_context, build_team_records,
    build_hk_workbook, build_hk_report_context,
)
import random
import io
import re
import traceback
from .cap import salary_of
from collections import Counter
import json
from pathlib import Path
from flask_socketio import emit, join_room
import threading
from . import socketio



main = Blueprint("main", __name__)

@main.route("/")
def index():
    return render_template("index.html")

@main.route("/baseball")
def start_baseball():
    saved_drafts = get_saved_baseball_drafts()
    cap_default, cap_options = cap_choices('bb')
    return render_template("baseball.html", saved_drafts=saved_drafts,
                           cap_default=cap_default, cap_options=cap_options)

@main.route("/show_bb_logos")
def show_bb_logos():
    human_teams = []
    bb_set = get_team_names(32, "bb", human_teams)
    return render_template("partials/show_logos.html", names=bb_set, sport="baseball")

@main.route("/bb_load", methods=["POST"])
def bb_load():
    filename = request.form.get("saved_draft_file", "").strip()

    if not filename:
        abort(400, "No draft file selected.")

    try:
        draft_data = load_saved_baseball_draft(filename)
    except FileNotFoundError:
        abort(404, "Draft file not found.")
    except ValueError as exc:
        abort(400, str(exc))

    meta    = draft_data.get("meta", {})
    draftname = meta.get("draftname", draft_data.get("draftname", ""))
    log     = draft_data.get("log", [])
    players = draft_data.get("players", [])

    # build team lists
    human_teams = []
    ai_set      = []
    for team in meta.get("teams", []):
        if team.get("type") == "human":
            human_teams.append(team.get("team_name"))
        else:
            ai_set.append(team.get("team_name"))

    # baseball roster slots
    roster_slots = ["C", "C", "1B", "2B", "SS", "3B", "LF", "CF", "RF",
                    "UT", "UT", "UT", "UT", "UT", "UT",
                    "S", "S", "S", "S", "S",
                    "R", "R", "R", "R", "R"]

    all_teams = [
        {"team_id": t["team_id"], "name": t["team_name"], "is_human": t["type"] == "human"}
        for t in meta["teams"]
    ]
    logo_rows = [all_teams[i:i+8] for i in range(0, len(all_teams), 8)]

    rosters = {}
    for entry in log:
        rosters.setdefault(entry['team_id'], []).append(entry)

    team_slots = {}
    roster_assignments = {}
    for t in meta["teams"]:
        picks = rosters.get(t["team_id"], [])
        n_bonus = sum(1 for e in picks if e.get('is_bonus'))
        slots = roster_slots + ["FLEX"] * n_bonus
        team_slots[t["team_id"]] = slots
        roster_assignments[t["team_id"]] = assign_picks_to_slots_bb(slots, picks)

    current_team_obj  = get_team_by_id(meta, meta.get('current_team_id', 1))
    current_team      = current_team_obj['team_name'] if current_team_obj else all_teams[0]['name']
    current_team_type = current_team_obj['type'] if current_team_obj else 'human'

    return render_template(
        "bbdraft.html",
        all_teams=all_teams,
        logo_rows=logo_rows,
        roster_slots=roster_slots,
        roster_assignments=roster_assignments,
        team_slots=team_slots,
        num_teams=meta.get("num_teams", 0),
        human_teams=human_teams,
        ai_set=ai_set,
        pool=meta.get("pool", ""),
        cap=meta.get("cap", ""),
        draftname=meta.get("draftname", draft_data.get("draftname", "")),
        players=players,
        label_by_id=roster_labels_bb(players),
        draft_log=log,
        draft_file=str(draft_data.get("player_path", "")),
        sport='bb',
        current_team=current_team,
        url_by_id=drafted_urls(players, "BaseballReferenceURL"),
        current_pick=meta['current_pick'],
        current_team_type=current_team_type,
    )

@main.route("/bb_confirm", methods=["POST"])
def bb_confirm():
    num_teams = int(request.form.get("num_teams"))
    human_teams = request.form.getlist("human_teams")
    pool = request.form.get("pool")
    cap = read_cap(request.form)
    draftname = request.form.get("draftname")
    selected_player_ids = request.form.getlist("selected_player_ids")
    ai_set = request.form.getlist("ai_set")

    num_human_teams = len(human_teams)

    if not ai_set:
        ai_set = get_team_names(
            num_teams - num_human_teams,
            "bb",
            human_teams
        )

    # FULL: final list immediately
    if pool == "full":
        people = load_baseball("full", num_teams)
        mode = "final_confirm"

    # RANDOM: final random list immediately
    elif pool == "random":
        people = load_baseball("random", num_teams)
        mode = "final_confirm"

    # CUSTOM, first visit: show all players with checkboxes
    elif pool == "custom" and not selected_player_ids:
        people = load_baseball("custom", num_teams)
        mode = "select_players"

    # CUSTOM, second visit: user selected players, now show final list
    elif pool == "custom" and selected_player_ids:
        all_players = load_baseball("custom", num_teams)

        selected_id_set = set(str(x) for x in selected_player_ids)

        people = [
            p for p in all_players
            if str(p.get("ID")) in selected_id_set or str(p.get("id")) in selected_id_set
        ]
        people = add_twins(people, all_players, "bb")

        mode = "final_confirm"

    else:
        raise ValueError(f"Unknown pool type: {pool}")

    return render_template(
        "bb_confirm.html",
        num_teams=num_teams,
        human_teams=human_teams,
        ai_set=ai_set,
        pool=pool,
        draftname=draftname,
        cap=cap,
        players=people,
        mode=mode,
        saved_names=[n[:-len("_bb.json")] for n in get_saved_baseball_drafts()],
    )

@main.route("/bb_draft", methods=["POST"])
def bb_draft():
    num_teams     = int(request.form.get("num_teams"))
    human_teams   = request.form.getlist("human_teams")
    ai_set        = request.form.getlist("ai_set")
    pool          = request.form.get("pool")
    cap           = request.form.get("cap")
    draftname     = request.form.get("draftname")
    selected_ids  = request.form.getlist("selected_player_ids")

    all_players = load_baseball("full", num_teams)

    if pool == "full":
        people = all_players
    else:
        id_set = set(str(x) for x in selected_ids)
        people = [p for p in all_players if str(p.get("id")) in id_set]

    # roster slot labels
    roster_slots = ["C", "C", "1B", "2B", "SS", "3B", "LF", "CF", "RF",
                    "UT", "UT", "UT", "UT", "UT", "UT",
                    "S", "S", "S", "S", "S",
                    "R", "R", "R", "R", "R"]

    output_path = Path("drafts") / f"{draftname}_bb.json"
    meta_path   = Path("drafts") / f"{draftname}_bb_meta.json"
    log_path    = Path("drafts") / f"{draftname}_bb_log.json"

    if not output_path.exists():
        initial_save_baseball_json(people, draftname)
    if not meta_path.exists():
        initial_save_baseball_meta_json(draftname, num_teams, human_teams, ai_set, pool, cap, output_path,
                                        berserker=read_berserker(request.form))
    if not log_path.exists():
        initial_save_baseball_log_json(draftname)

    with open(log_path, "r", encoding="utf-8") as f:
        draft_log = json.load(f)

    with open(meta_path, "r", encoding="utf-8") as f:
        meta = json.load(f)

    all_teams = [
        {"team_id": t["team_id"], "name": t["team_name"], "is_human": t["type"] == "human"}
        for t in meta["teams"]
    ]
    logo_rows = [all_teams[i:i+8] for i in range(0, len(all_teams), 8)]

    rosters = {}
    for entry in draft_log:
        rosters.setdefault(entry['team_id'], []).append(entry)

    team_slots = {}
    roster_assignments = {}
    for t in meta["teams"]:
        picks = rosters.get(t["team_id"], [])
        n_bonus = sum(1 for e in picks if e.get('is_bonus'))
        slots = roster_slots + ["FLEX"] * n_bonus
        team_slots[t["team_id"]] = slots
        roster_assignments[t["team_id"]] = assign_picks_to_slots_bb(slots, picks)

    # current picking team
    current_team_obj  = get_team_by_id(meta, meta.get('current_team_id', 1))
    current_team      = current_team_obj['team_name'] if current_team_obj else all_teams[0]['name']
    current_team_type = current_team_obj['type'] if current_team_obj else 'human'

    return render_template(
        "bbdraft.html",
        all_teams=all_teams,
        logo_rows=logo_rows,
        roster_slots=roster_slots,
        roster_assignments=roster_assignments,
        team_slots=team_slots,
        pool=pool,
        cap=cap,
        label_by_id=roster_labels_bb(people),
        draftname=draftname,
        players=people,
        draft_file=output_path,
        draft_log=draft_log,
        current_team=current_team,
        current_pick=meta['current_pick'],
        current_team_type=current_team_type,
        url_by_id=drafted_urls(output_path, "BaseballReferenceURL"),
        sport="bb"
    )

@main.route("/bb_delete", methods=["POST"])
def bb_delete():
    filename = request.form.get("delete_draft_file", "").strip()
    if not filename:
        abort(400, "No draft file selected.")
    try:
        delete_saved_draft(filename, "bb")
    except FileNotFoundError:
        abort(404, "Draft file not found.")
    except ValueError as exc:
        abort(400, str(exc))
    return redirect(url_for("main.start_baseball"))

@main.route("/bb_export/<draftname>")
def bb_export(draftname):
    if Path(draftname).name != draftname:
        abort(400, "Bad draft name.")
    if not (Path("drafts") / f"{draftname}_bb.json").exists():
        abort(404, "Draft not found.")

    wb = build_bb_workbook(draftname)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"{draftname}_rosters.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@main.route("/bb_report/<draftname>")
def bb_report(draftname):
    if Path(draftname).name != draftname:
        abort(400, "Bad draft name.")
    if not (Path("drafts") / f"{draftname}_bb.json").exists():
        abort(404, "Draft not found.")

    context = build_bb_report_context(draftname)
    for t in context["teams"]:       # full addresses, so the links also work from a saved copy of the report
        t["json_urls"] = {
            kind: url_for("main.bb_team_json", draftname=draftname, team_id=t["team_id"], kind=kind, _external=True)
            for kind in ("hitters", "pitchers")
        }

    html = render_template("report.html", **context)
    if request.args.get("view") == "1":      # ?view=1 shows it in the browser instead of downloading
        return html

    buf = io.BytesIO(html.encode("utf-8"))
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"{draftname}_baseball_report.html",
        mimetype="text/html",
    )


@main.route("/bb_team_json/<draftname>/<int:team_id>/<kind>")
def bb_team_json(draftname, team_id, kind):
    """One team's drafted hitters or pitchers as a JSON file shaped like the source data files."""
    if Path(draftname).name != draftname:
        abort(400, "Bad draft name.")
    if kind not in ("hitters", "pitchers"):
        abort(404)
    if not (Path("drafts") / f"{draftname}_bb.json").exists():
        abort(404, "Draft not found.")
    team = get_team_by_id(load_baseball_meta(draftname), team_id)
    if not team:
        abort(404, "Team not found.")

    records = build_team_records(draftname, team_id, kind)
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", f"{draftname}_{team['team_name']}_{kind}")
    return Response(
        json.dumps(records, indent=2, ensure_ascii=False),
        mimetype="application/json",
        headers={"Content-Disposition": f'attachment; filename="{safe}.json"'},
    )

#-------- BASKETBALL -----------------------------------------------------------------

@main.route("/basketball")
def start_basketball():
    saved_drafts = get_saved_basketball_drafts()
    cap_default, cap_options = cap_choices('bk')
    return render_template("basketball.html", saved_drafts=saved_drafts,
                           cap_default=cap_default, cap_options=cap_options)


@main.route("/show_bk_logos")
def show_bk_logos():
    human_teams = []
    bk_set = get_team_names(32, "bk", human_teams)
    return render_template("partials/show_logos.html", names=bk_set, sport="basketball")

@main.route("/bk_load", methods=["POST"])
def bk_load():
    filename = request.form.get("saved_draft_file", "").strip()

    if not filename:
        abort(400, "No draft file selected.")

    try:
        draft_data = load_saved_basketball_draft(filename)
    except FileNotFoundError:
        abort(404, "Draft file not found.")
    except ValueError as exc:
        abort(400, str(exc))

    meta    = draft_data.get("meta", {})
    draftname = meta.get("draftname", draft_data.get("draftname", ""))
    log     = draft_data.get("log", [])
    players = draft_data.get("players", [])

    # build team lists
    human_teams = []
    ai_set      = []
    for team in meta.get("teams", []):
        if team.get("type") == "human":
            human_teams.append(team.get("team_name"))
        else:
            ai_set.append(team.get("team_name"))

    # basketball roster slots
    roster_slots = list(BK_ROSTER_SLOTS)

    all_teams = [
        {"team_id": t["team_id"], "name": t["team_name"], "is_human": t["type"] == "human"}
        for t in meta["teams"]
    ]
    logo_rows = [all_teams[i:i+8] for i in range(0, len(all_teams), 8)]

    rosters = {}
    for entry in log:
        rosters.setdefault(entry['team_id'], []).append(entry)

    roster_assignments = {
        t["team_id"]: assign_picks_to_slots_bk(roster_slots, rosters.get(t["team_id"], []))
        for t in meta["teams"]
    }

    # current picking team
    current_team_obj  = get_team_by_id(meta, meta.get('current_team_id', 1))
    current_team      = current_team_obj['team_name'] if current_team_obj else all_teams[0]['name']
    current_team_type = current_team_obj['type'] if current_team_obj else 'human'


    return render_template(
        "bkdraft.html",
        all_teams=all_teams,
        logo_rows=logo_rows,
        roster_slots=roster_slots,
        roster_assignments=roster_assignments,
        num_teams=meta.get("num_teams", 0),
        human_teams=human_teams,
        ai_set=ai_set,
        pool=meta.get("pool", ""),
        cap=meta.get("cap", ""),
        draftname=meta.get("draftname", draft_data.get("draftname", "")),
        players=players,
        draft_log=log,
        draft_file=str(draft_data.get("player_path", "")),
        current_team=current_team,
        url_by_id=drafted_urls(players, "BasketballReferenceURL"),
        current_team_type=current_team_type,
        sport='bk'
    )

@main.route("/bk_confirm", methods=["POST"])
def bk_confirm():
    num_teams = int(request.form.get("num_teams"))
    human_teams = request.form.getlist("human_teams")
    pool = request.form.get("pool")
    cap = read_cap(request.form)
    draftname = request.form.get("draftname")
    selected_player_ids = request.form.getlist("selected_player_ids")
    ai_set = request.form.getlist("ai_set")

    num_human_teams = len(human_teams)

    if not ai_set:
        ai_set = get_team_names(
            num_teams - num_human_teams,
            "bk",
            human_teams
        )

    # FULL: final list immediately
    if pool == "full":
        people = load_basketball("full", num_teams)
        mode = "final_confirm"

    # RANDOM: final random list immediately
    elif pool == "random":
        people = load_basketball("random", num_teams)
        mode = "final_confirm"

    # CUSTOM, first visit: show all players with checkboxes
    elif pool == "custom" and not selected_player_ids:
        people = load_basketball("custom", num_teams)
        mode = "select_players"

    # CUSTOM, second visit: user selected players, now show final list
    elif pool == "custom" and selected_player_ids:
        all_players = load_basketball("custom", num_teams)

        selected_id_set = set(str(x) for x in selected_player_ids)

        people = [
            p for p in all_players
            if str(p.get("ID")) in selected_id_set or str(p.get("id")) in selected_id_set
        ]

        mode = "final_confirm"

    else:
        raise ValueError(f"Unknown pool type: {pool}")

    return render_template(
        "bk_confirm.html",
        num_teams=num_teams,
        human_teams=human_teams,
        ai_set=ai_set,
        pool=pool,
        draftname=draftname,
        cap=cap,
        players=people,
        mode=mode,
        saved_names=[n[:-len("_bk.json")] for n in get_saved_basketball_drafts()],
    )


@main.route("/bk_draft", methods=["POST"])
def bk_draft():
    num_teams     = int(request.form.get("num_teams"))
    human_teams   = request.form.getlist("human_teams")
    ai_set        = request.form.getlist("ai_set")
    pool          = request.form.get("pool")
    cap           = request.form.get("cap")
    draftname     = request.form.get("draftname")
    selected_ids  = request.form.getlist("selected_player_ids")

    all_players = load_basketball("full", num_teams)

    if pool == "full":
        people = all_players
    else:
        id_set = set(str(x) for x in selected_ids)
        people = [p for p in all_players if str(p.get("id")) in id_set]

    # roster slot labels
    roster_slots = list(BK_ROSTER_SLOTS)

    output_path = Path("drafts") / f"{draftname}_bk.json"
    meta_path   = Path("drafts") / f"{draftname}_bk_meta.json"
    log_path    = Path("drafts") / f"{draftname}_bk_log.json"

    if not output_path.exists():
        initial_save_basketball_json(people, draftname)
    if not meta_path.exists():
        initial_save_basketball_meta_json(draftname, num_teams, human_teams, ai_set, pool, cap, output_path,
                                          berserker=read_berserker(request.form))
    if not log_path.exists():
        initial_save_basketball_log_json(draftname)

    with open(log_path, "r", encoding="utf-8") as f:
        draft_log = json.load(f)

    with open(meta_path, "r", encoding="utf-8") as f:
        meta = json.load(f)

    all_teams = [
        {"team_id": t["team_id"], "name": t["team_name"], "is_human": t["type"] == "human"}
        for t in meta["teams"]
    ]
    logo_rows = [all_teams[i:i+8] for i in range(0, len(all_teams), 8)]

    rosters = {}
    for entry in draft_log:
        rosters.setdefault(entry['team_id'], []).append(entry)

    roster_assignments = {
        t["team_id"]: assign_picks_to_slots_bk(roster_slots, rosters.get(t["team_id"], []))
        for t in meta["teams"]
    }

    # current picking team
    current_team_obj  = get_team_by_id(meta, meta.get('current_team_id', 1))
    current_team      = current_team_obj['team_name'] if current_team_obj else all_teams[0]['name']
    current_team_type = current_team_obj['type'] if current_team_obj else 'human'

    return render_template(
        "bkdraft.html",
        all_teams=all_teams,
        logo_rows=logo_rows,
        roster_slots=roster_slots,
        roster_assignments=roster_assignments,
        pool=pool,
        cap=cap,
        draftname=draftname,
        players=people,
        draft_file=output_path,
        draft_log=draft_log,
        current_team=current_team,
        url_by_id=drafted_urls(output_path, "BasketballReferenceURL"),
        current_team_type=current_team_type,
        sport="bk"
    )

@main.route("/bk_delete", methods=["POST"])
def bk_delete():
    filename = request.form.get("delete_draft_file", "").strip()
    if not filename:
        abort(400, "No draft file selected.")
    try:
        delete_saved_draft(filename, "bk")
    except FileNotFoundError:
        abort(404, "Draft file not found.")
    except ValueError as exc:
        abort(400, str(exc))
    return redirect(url_for("main.start_basketball"))


@main.route("/bk_export/<draftname>")
def bk_export(draftname):
    if Path(draftname).name != draftname:
        abort(400, "Bad draft name.")
    if not (Path("drafts") / f"{draftname}_bk.json").exists():
        abort(404, "Draft not found.")

    wb = build_bk_workbook(draftname)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"{draftname}_rosters.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@main.route("/bk_report/<draftname>")
def bk_report(draftname):
    if Path(draftname).name != draftname:
        abort(400, "Bad draft name.")
    if not (Path("drafts") / f"{draftname}_bk.json").exists():
        abort(404, "Draft not found.")

    html = render_template("report.html", **build_bk_report_context(draftname))
    if request.args.get("view") == "1":
        return html

    buf = io.BytesIO(html.encode("utf-8"))
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"{draftname}_basketball_report.html",
        mimetype="text/html",
    )

# --------- FOOTBALL -------------------------------------------------------------

@main.route("/football")
def start_football():
    saved_drafts = get_saved_football_drafts()
    cap_default, cap_options = cap_choices('fb')
    return render_template("football.html", saved_drafts=saved_drafts,
                           cap_default=cap_default, cap_options=cap_options)

@main.route("/show_fb_logos")
def show_fb_logos():
    human_teams = []
    fb_set = get_team_names(32, "fb", human_teams)
    return render_template("partials/show_logos.html", names=fb_set, sport="football")

@main.route("/fb_confirm", methods=["POST"])
def fb_confirm():
    num_teams = int(request.form.get("num_teams"))
    human_teams = request.form.getlist("human_teams")
    pool = request.form.get("pool")
    cap = read_cap(request.form)
    draftname = request.form.get("draftname")
    selected_player_ids = request.form.getlist("selected_player_ids")
    ai_set = request.form.getlist("ai_set")

    num_human_teams = len(human_teams)

    if not ai_set:
        ai_set = get_team_names(
            num_teams - num_human_teams,
            "fb",
            human_teams
        )

    # FULL: final list immediately
    if pool == "full":
        people = load_football("full", num_teams)
        mode = "final_confirm"

    # RANDOM: final random list immediately
    elif pool == "random":
        people = load_football("random", num_teams)
        mode = "final_confirm"

    # CUSTOM, first visit: show all players with checkboxes
    elif pool == "custom" and not selected_player_ids:
        people = load_football("custom", num_teams)
        mode = "select_players"

    # CUSTOM, second visit: user selected players, now show final list
    elif pool == "custom" and selected_player_ids:
        all_players = load_football("custom", num_teams)

        selected_id_set = set(str(x) for x in selected_player_ids)

        people = [
            p for p in all_players
            if str(p.get("ID")) in selected_id_set or str(p.get("id")) in selected_id_set
        ]
        people = add_twins(people, all_players, "fb")

        mode = "final_confirm"

    else:
        raise ValueError(f"Unknown pool type: {pool}")

    return render_template(
        "fb_confirm.html",
        num_teams=num_teams,
        human_teams=human_teams,
        ai_set=ai_set,
        pool=pool,
        draftname=draftname,
        cap=cap,
        players=people,
        mode=mode,
        saved_names=[n[:-len("_fb.json")] for n in get_saved_football_drafts()],
    )

@main.route("/fb_load", methods=["POST"])
def fb_load():
    filename = request.form.get("saved_draft_file", "").strip()

    if not filename:
        abort(400, "No draft file selected.")

    try:
        draft_data = load_saved_football_draft(filename)
    except FileNotFoundError:
        abort(404, "Draft file not found.")
    except ValueError as exc:
        abort(400, str(exc))

    meta    = draft_data.get("meta", {})
    draftname = meta.get("draftname", draft_data.get("draftname", ""))
    log     = draft_data.get("log", [])
    players = draft_data.get("players", [])

    # build team lists
    human_teams = []
    ai_set      = []
    for team in meta.get("teams", []):
        if team.get("type") == "human":
            human_teams.append(team.get("team_name"))
        else:
            ai_set.append(team.get("team_name"))

    # football roster slots
    roster_slots = ["QB", "QB", "HB", "HB", "FB", "TE", "TE",
                    "WR", "WR", "WR", "WR", "Def", "Special"]

    all_teams = [
        {"team_id": t["team_id"], "name": t["team_name"], "is_human": t["type"] == "human"}
        for t in meta["teams"]
    ]
    logo_rows = [all_teams[i:i+8] for i in range(0, len(all_teams), 8)]

    rosters = {}
    for entry in log:
        rosters.setdefault(entry['team_id'], []).append(entry)

    team_slots = {}
    roster_assignments = {}
    for t in meta["teams"]:
        picks = rosters.get(t["team_id"], [])
        n_bonus = sum(1 for e in picks if e.get('is_bonus'))
        slots = roster_slots + ["FLEX"] * n_bonus
        team_slots[t["team_id"]] = slots
        roster_assignments[t["team_id"]] = assign_picks_to_slots_fb(slots, picks)

    # current picking team
    current_team_obj  = get_team_by_id(meta, meta.get('current_team_id', 1))
    current_team      = current_team_obj['team_name'] if current_team_obj else all_teams[0]['name']
    current_team_type = current_team_obj['type'] if current_team_obj else 'human'


    return render_template(
        "fbdraft.html",
        all_teams=all_teams,
        logo_rows=logo_rows,
        roster_slots=roster_slots,
        roster_assignments=roster_assignments,
        team_slots=team_slots,
        current_pick=meta['current_pick'],
        num_teams=meta.get("num_teams", 0),
        human_teams=human_teams,
        ai_set=ai_set,
        pool=meta.get("pool", ""),
        cap=meta.get("cap", ""),
        draftname=meta.get("draftname", draft_data.get("draftname", "")),
        players=players,
        draft_log=log,
        draft_file=str(draft_data.get("player_path", "")),
        current_team=current_team,
        url_by_id=drafted_urls(players, "FootballReferenceURL"),
        current_team_type=current_team_type,
        sport='fb'
    )


@main.route("/fb_draft", methods=["POST"])
def fb_draft():
    num_teams     = int(request.form.get("num_teams"))
    human_teams   = request.form.getlist("human_teams")
    ai_set        = request.form.getlist("ai_set")
    pool          = request.form.get("pool")
    cap           = request.form.get("cap")
    draftname     = request.form.get("draftname")
    selected_ids  = request.form.getlist("selected_player_ids")

    all_players = load_football("full", num_teams)

    if pool == "full":
        people = all_players
    else:
        id_set = set(str(x) for x in selected_ids)
        people = [p for p in all_players if str(p.get("id")) in id_set]

    # roster slot labels
    roster_slots = ["QB", "QB", "HB", "HB", "FB", "TE", "TE",
                    "WR", "WR", "WR", "WR", "Def", "Special"]

    output_path = Path("drafts") / f"{draftname}_fb.json"
    meta_path   = Path("drafts") / f"{draftname}_fb_meta.json"
    log_path    = Path("drafts") / f"{draftname}_fb_log.json"

    if not output_path.exists():
        initial_save_football_json(people, draftname)
    if not meta_path.exists():
        initial_save_football_meta_json(draftname, num_teams, human_teams, ai_set, pool, cap, output_path,
                                        berserker=read_berserker(request.form))
    if not log_path.exists():
        initial_save_football_log_json(draftname)

    with open(log_path, "r", encoding="utf-8") as f:
        draft_log = json.load(f)

    with open(meta_path, "r", encoding="utf-8") as f:
        meta = json.load(f)

    all_teams = [
        {"team_id": t["team_id"], "name": t["team_name"], "is_human": t["type"] == "human"}
        for t in meta["teams"]
    ]
    logo_rows = [all_teams[i:i+8] for i in range(0, len(all_teams), 8)]

    rosters = {}
    for entry in draft_log:
        rosters.setdefault(entry['team_id'], []).append(entry)

    team_slots = {}
    roster_assignments = {}
    for t in meta["teams"]:
        picks = rosters.get(t["team_id"], [])
        n_bonus = sum(1 for e in picks if e.get('is_bonus'))
        slots = roster_slots + ["FLEX"] * n_bonus
        team_slots[t["team_id"]] = slots
        roster_assignments[t["team_id"]] = assign_picks_to_slots_fb(slots, picks)

    # current picking team
    current_team_obj  = get_team_by_id(meta, meta.get('current_team_id', 1))
    current_team      = current_team_obj['team_name'] if current_team_obj else all_teams[0]['name']
    current_team_type = current_team_obj['type'] if current_team_obj else 'human'

    return render_template(
        "fbdraft.html",
        all_teams=all_teams,
        logo_rows=logo_rows,
        roster_slots=roster_slots,
        roster_assignments=roster_assignments,
        team_slots=team_slots,
        current_pick=meta['current_pick'],
        pool=pool,
        cap=cap,
        draftname=draftname,
        players=people,
        draft_file=output_path,
        draft_log=draft_log,
        current_team=current_team,
        url_by_id=drafted_urls(output_path, "FootballReferenceURL"),
        current_team_type=current_team_type,
        sport="fb"
    )

@main.route("/fb_delete", methods=["POST"])
def fb_delete():
    filename = request.form.get("delete_draft_file", "").strip()
    if not filename:
        abort(400, "No draft file selected.")
    try:
        delete_saved_draft(filename, "fb")
    except FileNotFoundError:
        abort(404, "Draft file not found.")
    except ValueError as exc:
        abort(400, str(exc))
    return redirect(url_for("main.start_football"))


@main.route("/fb_export/<draftname>")
def fb_export(draftname):
    if Path(draftname).name != draftname:
        abort(400, "Bad draft name.")
    if not (Path("drafts") / f"{draftname}_fb.json").exists():
        abort(404, "Draft not found.")

    wb = build_fb_workbook(draftname)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"{draftname}_rosters.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

@main.route("/fb_report/<draftname>")
def fb_report(draftname):
    if Path(draftname).name != draftname:
        abort(400, "Bad draft name.")
    if not (Path("drafts") / f"{draftname}_fb.json").exists():
        abort(404, "Draft not found.")

    html = render_template("report.html", **build_fb_report_context(draftname))
    if request.args.get("view") == "1":
        return html

    buf = io.BytesIO(html.encode("utf-8"))
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"{draftname}_football_report.html",
        mimetype="text/html",
    )

# --------- HOCKEY ---------------------------------------------------------------
# Hockey's pages. Same flow as the other sports:
#   /hockey (setup page) -> /hk_confirm (confirm page) -> /hk_draft (the draft board)
#   /hk_load reopens a saved draft; /hk_delete removes one; /hk_export and /hk_report are the
#   Excel and HTML exports. The roster is HK_ROSTER_SLOTS (services.py): C, LW, RW, LD, RD, G, G, BN x4.

@main.route("/hockey")
def start_hockey():
    """
    PURPOSE:
        Show the hockey setup page (new draft form + saved drafts list).

    ARGUMENTS:
        none (Flask calls it for the "/hockey" address).

    CALLED BY:
        - the browser: the Hockey card on index.html, and the "Home" link on the hockey draft board.

    RETURNS:
        str -- the rendered hockey.html page.
    """
    saved_drafts = get_saved_hockey_drafts()
    cap_default, cap_options = cap_choices('hk')
    return render_template("hockey.html", saved_drafts=saved_drafts,
                           cap_default=cap_default, cap_options=cap_options)


@main.route("/show_hk_logos")
def show_hk_logos():
    """
    PURPOSE:
        The team-picker grid (all 32 fictional hockey teams) that the setup page loads with htmx.

    ARGUMENTS:
        none

    CALLED BY:
        - the browser: partials/setup_ui.html (hx-get, as soon as the hockey setup page loads).

    RETURNS:
        str -- the rendered partials/show_logos.html snippet.
    """
    return render_template("partials/show_logos.html", names=get_team_names(32, "hk", []), sport="hockey")


def _hk_board(meta, log, players, draftname, pool, cap, url_source, draft_file):
    """
    PURPOSE:
        Build the hockey draft board page. hk_draft (new draft) and hk_load (saved draft) both end here
        so the two can never drift apart.

    ARGUMENTS:
        meta       (dict)        -- the draft's meta (teams, current pick, ...).
        log        (list[dict])  -- the pick log so far.
        players    (list[dict])  -- the pool to show.
        draftname  (str)         -- the draft's name.
        pool, cap  (str)         -- the pool type and salary cap from the meta / form.
        url_source (list | Path) -- where drafted_urls reads drafted players from.
        draft_file (str | Path)  -- the player file's path (passed through to the template).

    CALLED BY:
        - routes.py: hk_draft and hk_load.

    RETURNS:
        str -- the rendered hkdraft.html page.
    """
    roster_slots = list(HK_ROSTER_SLOTS)
    all_teams = [
        {"team_id": t["team_id"], "name": t["team_name"], "is_human": t["type"] == "human"}
        for t in meta["teams"]
    ]
    rosters = {}
    for entry in log:
        rosters.setdefault(entry['team_id'], []).append(entry)
    roster_assignments = {
        t["team_id"]: assign_picks_to_slots_hk(roster_slots, rosters.get(t["team_id"], []))
        for t in meta["teams"]
    }

    current_team_obj  = get_team_by_id(meta, meta.get('current_team_id', 1))
    current_team      = current_team_obj['team_name'] if current_team_obj else all_teams[0]['name']
    current_team_type = current_team_obj['type'] if current_team_obj else 'human'

    return render_template(
        "hkdraft.html",
        all_teams=all_teams,
        roster_slots=roster_slots,
        roster_assignments=roster_assignments,
        pool=pool,
        cap=cap,
        draftname=draftname,
        players=players,
        draft_file=str(draft_file),
        draft_log=log,
        current_team=current_team,
        current_pick=meta['current_pick'],
        current_team_type=current_team_type,
        url_by_id=drafted_urls(url_source, "HockeyReferenceURL"),
        sport="hk",
    )


@main.route("/hk_load", methods=["POST"])
def hk_load():
    """
    PURPOSE:
        Reopen a saved hockey draft (the "Open" button on the setup page) and show its board.

    ARGUMENTS:
        none (reads "saved_draft_file" from the posted form).

    CALLED BY:
        - the browser: the Open button on hockey.html (partials/setup_ui.html).

    RETURNS:
        str -- the draft board. 400 if no file was chosen or it isn't a hockey file, 404 if missing.
    """
    filename = request.form.get("saved_draft_file", "").strip()
    if not filename:
        abort(400, "No draft file selected.")
    try:
        draft_data = load_saved_hockey_draft(filename)
    except FileNotFoundError:
        abort(404, "Draft file not found.")
    except ValueError as exc:
        abort(400, str(exc))

    meta    = draft_data.get("meta", {})
    players = draft_data.get("players", [])
    return _hk_board(
        meta, draft_data.get("log", []), players,
        meta.get("draftname", draft_data.get("draftname", "")),
        meta.get("pool", ""), meta.get("cap", ""),
        players, draft_data.get("player_path", ""),
    )


@main.route("/hk_confirm", methods=["POST"])
def hk_confirm():
    """
    PURPOSE:
        The hockey confirm page: shows the settings and the pool, lets a "custom" draft hand-pick its
        players, then asks for the draft's name. Same flow as bk_confirm.

    ARGUMENTS:
        none (reads num_teams, human_teams, pool, cap, draftname, selected_player_ids, ai_set).

    CALLED BY:
        - the browser: the setup form on hockey.html, and the custom-pool form on hk_confirm.html.

    RETURNS:
        str -- the rendered hk_confirm.html page.
    """
    num_teams = int(request.form.get("num_teams"))
    human_teams = request.form.getlist("human_teams")
    pool = request.form.get("pool")
    cap = read_cap(request.form)
    draftname = request.form.get("draftname")
    selected_player_ids = request.form.getlist("selected_player_ids")
    ai_set = request.form.getlist("ai_set")

    if not ai_set:
        ai_set = get_team_names(num_teams - len(human_teams), "hk", human_teams)

    if pool in ("full", "random"):
        people = load_hockey(pool, num_teams)
        mode = "final_confirm"
    elif pool == "custom" and not selected_player_ids:
        people = load_hockey("custom", num_teams)
        mode = "select_players"
    elif pool == "custom":
        selected_id_set = set(str(x) for x in selected_player_ids)
        people = [p for p in load_hockey("custom", num_teams) if str(p.get("id")) in selected_id_set]
        mode = "final_confirm"
    else:
        raise ValueError(f"Unknown pool type: {pool}")

    return render_template(
        "hk_confirm.html",
        num_teams=num_teams,
        human_teams=human_teams,
        ai_set=ai_set,
        pool=pool,
        draftname=draftname,
        cap=cap,
        players=people,
        mode=mode,
        saved_names=[n[:-len("_hk.json")] for n in get_saved_hockey_drafts()],
    )


@main.route("/hk_draft", methods=["POST"])
def hk_draft():
    """
    PURPOSE:
        Start a NEW hockey draft (or reopen it if the files already exist): save the player, meta and
        log files the first time, then show the draft board.

    ARGUMENTS:
        none (reads the confirm page's form: num_teams, human_teams, ai_set, pool, cap, draftname,
        selected_player_ids, berserker).

    CALLED BY:
        - the browser: the "Start draft" button on hk_confirm.html.

    RETURNS:
        str -- the rendered hkdraft.html page.
    """
    num_teams    = int(request.form.get("num_teams"))
    human_teams  = request.form.getlist("human_teams")
    ai_set       = request.form.getlist("ai_set")
    pool         = request.form.get("pool")
    cap          = request.form.get("cap")
    draftname    = request.form.get("draftname")
    selected_ids = request.form.getlist("selected_player_ids")

    all_players = load_hockey("full", num_teams)
    if pool == "full":
        people = all_players
    else:
        id_set = set(str(x) for x in selected_ids)
        people = [p for p in all_players if str(p.get("id")) in id_set]

    output_path = Path("drafts") / f"{draftname}_hk.json"
    meta_path   = Path("drafts") / f"{draftname}_hk_meta.json"
    log_path    = Path("drafts") / f"{draftname}_hk_log.json"

    if not output_path.exists():
        initial_save_hockey_json(people, draftname)
    if not meta_path.exists():
        initial_save_hockey_meta_json(draftname, num_teams, human_teams, ai_set, pool, cap, output_path,
                                      berserker=read_berserker(request.form))
    if not log_path.exists():
        initial_save_hockey_log_json(draftname)

    with open(log_path, "r", encoding="utf-8") as f:
        draft_log = json.load(f)
    with open(output_path, "r", encoding="utf-8") as f:
        saved_players = json.load(f)        # the saved file, so a reopened draft shows who's taken
    meta = load_hockey_meta(draftname)

    return _hk_board(meta, draft_log, saved_players, draftname, pool, cap, saved_players, output_path)


@main.route("/hk_delete", methods=["POST"])
def hk_delete():
    """
    PURPOSE:
        Delete a saved hockey draft (all three files), then go back to the hockey setup page.

    ARGUMENTS:
        none (reads "delete_draft_file" from the posted form).

    CALLED BY:
        - the browser: the Delete button on hockey.html (setup.js asks "are you sure?" first).

    RETURNS:
        a redirect to /hockey. 400 / 404 on a bad or missing file.
    """
    filename = request.form.get("delete_draft_file", "").strip()
    if not filename:
        abort(400, "No draft file selected.")
    try:
        delete_saved_draft(filename, "hk")
    except FileNotFoundError:
        abort(404, "Draft file not found.")
    except ValueError as exc:
        abort(400, str(exc))
    return redirect(url_for("main.start_hockey"))


@main.route("/hk_export/<draftname>")
def hk_export(draftname):
    """
    PURPOSE:
        Download the hockey Excel workbook: one tab per team (skaters block, then goalies block).

    ARGUMENTS:
        draftname (str) -- from the address.

    CALLED BY:
        - the browser: "Export Excel" on the hockey draft board.

    RETURNS:
        the .xlsx file as a download. 400 on a bad name, 404 if the draft doesn't exist.
    """
    if Path(draftname).name != draftname:
        abort(400, "Bad draft name.")
    if not (Path("drafts") / f"{draftname}_hk.json").exists():
        abort(404, "Draft not found.")

    wb = build_hk_workbook(draftname)
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"{draftname}_rosters.xlsx",
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@main.route("/hk_report/<draftname>")
def hk_report(draftname):
    """
    PURPOSE:
        The hockey HTML report (download, or view in the browser with ?view=1).

    ARGUMENTS:
        draftname (str) -- from the address.

    CALLED BY:
        - the browser: "Export Report" / "View Report" on the hockey draft board.

    RETURNS:
        the report as a download, or as a page when ?view=1. 400 / 404 like hk_export.
    """
    if Path(draftname).name != draftname:
        abort(400, "Bad draft name.")
    if not (Path("drafts") / f"{draftname}_hk.json").exists():
        abort(404, "Draft not found.")

    html = render_template("report.html", **build_hk_report_context(draftname))
    if request.args.get("view") == "1":
        return html

    buf = io.BytesIO(html.encode("utf-8"))
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"{draftname}_hockey_report.html",
        mimetype="text/html",
    )

# ------ AI CALLS (Baseball) -------------

def make_ai_pick_bb(draftname):
    """
    Makes one AI-selected pick for whichever team is currently on the clock
    -- AI team or a human whose timer expired. Returns the pick_made payload,
    or None if the draft is already full / something's missing.
    """
    roster_slots = ["C", "C", "1B", "2B", "SS", "3B", "LF", "CF", "RF",
                    "UT", "UT", "UT", "UT", "UT", "UT",
                    "S", "S", "S", "S", "S",
                    "R", "R", "R", "R", "R"]

    draft_path = Path("drafts") / f"{draftname}_bb.json"
    log_path   = Path("drafts") / f"{draftname}_bb_log.json"

    meta    = load_baseball_meta(draftname)
    team_id = meta['current_team_id']
    team    = get_team_by_id(meta, team_id)

    if not team:
        return None

    total_slots = meta['num_teams'] * len(roster_slots)
    if meta['current_pick'] > total_slots:
        return None

    with open(draft_path, "r", encoding="utf-8") as f:
        players = json.load(f)
    with open(log_path, "r", encoding="utf-8") as f:
        log = json.load(f)

    team_picks         = [e for e in log if e['team_id'] == team_id]
    team_slots         = roster_slots + ["FLEX"] * sum(1 for e in team_picks if e.get('is_bonus'))
    round_num          = (meta['current_pick'] - 1) // meta['num_teams'] + 1
    cap                = meta.get('cap')
    salary_cap_enabled = parse_salary(cap) > 0

    player_id = ai_select_bb(team, team_slots, team_picks, players, round_num, cap, salary_cap_enabled)

    if player_id is None:
        undrafted = [p for p in players if p.get('team_id', 0) == 0]
        if not undrafted:
            return None
        undrafted.sort(key=lambda p: parse_salary(p.get('s_sal')))
        player_id = undrafted[0].get('id')

    player = next((p for p in players if str(p.get('id')) == str(player_id)), None)
    if not player:
        return None

    pick_num = meta['current_pick']
    player['team_id'] = team_id

    # two-way players bring their twin along
    bonus = maybe_add_twin_bb(player, players, team, pick_num, log_path)

    with open(draft_path, "w", encoding="utf-8") as f:
        json.dump(players, f, indent=2)

    # advance to the next pick
    meta['current_pick'] += 1
    meta['current_team_id'] = get_next_team_id(meta)
    next_team = get_team_by_id(meta, meta['current_team_id'])

    entry = {
        "pick":            pick_num,
        "team_id":         team_id,
        "team":            team['team_name'],
        "player":          f"{player.get('FirstName')} {player.get('LastName')}",
        "pos":             player.get('short_pos') or player.get('Pos', ''),
        "id":              str(player_id),
        "next_team":       next_team['team_name'] if next_team else '',
        "next_team_type":  next_team['type'] if next_team else '',
        "auto_picked":     team['type'] == 'human',
    }
    append_to_log(log_path, entry)
    if bonus:
        append_to_log(log_path, bonus)
    save_baseball_meta(draftname, meta)

    return {**entry, 'next_pick': meta['current_pick'], 'bonus': bonus}


def run_ai_picks_bb(draftname):
    key = (draftname, 'bb')
    if key in AI_LOOPS:
        return
    AI_LOOPS.add(key)
    try:
        while key in RUNNING_DRAFTS:
            # nobody is watching (tab closed or mid-refresh): hold here instead of picking.
            # If a viewer comes back, picking resumes; if not, pause_if_still_empty() pauses
            # the draft, which ends this loop.
            if viewer_count(key) == 0:
                socketio.sleep(0.5)
                continue

            meta = load_baseball_meta(draftname)
            team = get_team_by_id(meta, meta['current_team_id'])
            if not team or team['type'] != 'ai':
                break

            entry = make_ai_pick_bb(draftname)
            if entry is None:
                break

            socketio.emit('pick_made', entry, to=draft_room(draftname, 'bb'))

            if is_draft_complete(load_baseball_meta(draftname), 'bb'):
                socketio.emit('draft_complete', {'draftname': draftname}, to=draft_room(draftname, 'bb'))
                break

            socketio.sleep(1.5)
    finally:
        AI_LOOPS.discard(key)

# ------ AI CALLS (Basketball) --------

def make_ai_pick_bk(draftname):
    """Basketball equivalent of make_ai_pick_bb."""
    roster_slots = list(BK_ROSTER_SLOTS)

    draft_path = Path("drafts") / f"{draftname}_bk.json"
    log_path   = Path("drafts") / f"{draftname}_bk_log.json"

    meta    = load_basketball_meta(draftname)
    team_id = meta['current_team_id']
    team    = get_team_by_id(meta, team_id)

    if not team:
        return None

    total_slots = meta['num_teams'] * len(roster_slots)
    if meta['current_pick'] > total_slots:
        return None

    with open(draft_path, "r", encoding="utf-8") as f:
        players = json.load(f)
    with open(log_path, "r", encoding="utf-8") as f:
        log = json.load(f)

    team_picks         = [e for e in log if e['team_id'] == team_id]
    round_num          = (meta['current_pick'] - 1) // meta['num_teams'] + 1
    cap                = meta.get('cap')
    salary_cap_enabled = parse_salary(cap) > 0

    try:
        player_id = ai_select_bk(team, roster_slots, team_picks, players, round_num, cap, salary_cap_enabled)
    except Exception:
        traceback.print_exc()
        player_id = None

    if player_id is None:
        print(f">>> BK AI fallback: {team['team_name']} at pick {meta['current_pick']}")
        # the fallback respects the open slot: a defense if only the Def slot is left, otherwise a player
        open_labels = open_position_lottery_bk(roster_slots, team_picks)
        need_def = bool(open_labels) and all(label == 'Def' for label in open_labels)
        undrafted = [
            p for p in players
            if p.get('team_id', 0) == 0 and (p.get('kind') == 'defense') == need_def
        ]
        if not undrafted:
            return None
        if need_def:
            undrafted.sort(key=lambda p: (-parse_salary(p.get('Salary')), random.random()))
        else:
            undrafted.sort(key=lambda p: (-to_float(p.get('ptspgm')), random.random()))
        player_id = undrafted[0].get('id')

    player = next((p for p in players if str(p.get('id')) == str(player_id)), None)
    if not player:
        return None

    pick_num = meta['current_pick']
    player['team_id'] = team_id
    with open(draft_path, "w", encoding="utf-8") as f:
        json.dump(players, f, indent=2)

    meta['current_pick'] += 1
    meta['current_team_id'] = get_next_team_id(meta)
    next_team = get_team_by_id(meta, meta['current_team_id'])

    entry = {
        "pick":            pick_num,
        "team_id":         team_id,
        "team":            team['team_name'],
        "player":          player.get('name') or f"{player.get('FirstName', '')} {player.get('LastName', '')}".strip(),
        "pos":             player.get('short_pos') or player.get('Pos', ''),
        "id":              str(player_id),
        "next_team":       next_team['team_name'] if next_team else '',
        "next_team_type":  next_team['type'] if next_team else '',
        "auto_picked":     team['type'] == 'human',
    }
    append_to_log(log_path, entry)
    save_basketball_meta(draftname, meta)

    return entry


def run_ai_picks_bk(draftname):
    key = (draftname, 'bk')
    if key in AI_LOOPS:
        return
    AI_LOOPS.add(key)
    try:
        while key in RUNNING_DRAFTS:
            # nobody is watching (tab closed or mid-refresh): hold here instead of picking.
            # If a viewer comes back, picking resumes; if not, pause_if_still_empty() pauses
            # the draft, which ends this loop.
            if viewer_count(key) == 0:
                socketio.sleep(0.5)
                continue

            meta = load_basketball_meta(draftname)
            team = get_team_by_id(meta, meta['current_team_id'])
            if not team or team['type'] != 'ai':
                break

            entry = make_ai_pick_bk(draftname)
            if entry is None:
                break

            socketio.emit('pick_made', entry, to=draft_room(draftname, 'bk'))

            if is_draft_complete(load_basketball_meta(draftname), 'bk'):
                socketio.emit('draft_complete', {'draftname': draftname}, to=draft_room(draftname, 'bk'))
                break

            socketio.sleep(1.5)
    finally:
        AI_LOOPS.discard(key)

# ------ AI CALLS (FOOTBALL) --------

def make_ai_pick_fb(draftname):
    """Football equivalent of make_ai_pick_bb/bk."""
    roster_slots = ["QB", "QB", "HB", "HB", "FB", "TE", "TE",
                    "WR", "WR", "WR", "WR", "Def", "Special"]

    draft_path = Path("drafts") / f"{draftname}_fb.json"
    log_path   = Path("drafts") / f"{draftname}_fb_log.json"

    meta    = load_football_meta(draftname)
    team_id = meta['current_team_id']
    team    = get_team_by_id(meta, team_id)

    if not team:
        return None

    total_slots = meta['num_teams'] * len(roster_slots)
    if meta['current_pick'] > total_slots:
        return None

    with open(draft_path, "r", encoding="utf-8") as f:
        players = json.load(f)
    with open(log_path, "r", encoding="utf-8") as f:
        log = json.load(f)

    team_picks         = [e for e in log if e['team_id'] == team_id]
    team_slots         = roster_slots + ["FLEX"] * sum(1 for e in team_picks if e.get('is_bonus'))
    round_num          = (meta['current_pick'] - 1) // meta['num_teams'] + 1
    cap                = meta.get('cap')
    salary_cap_enabled = parse_salary(cap) > 0

    try:
        player_id = ai_select_fb(team, team_slots, team_picks, players, round_num, cap, salary_cap_enabled)
    except Exception:
        traceback.print_exc()
        player_id = None

    if player_id is None:
        print(f">>> FB fallback (cheapest undrafted) for {team['team_name']} at pick {meta['current_pick']}")
        undrafted = [p for p in players if p.get('team_id', 0) == 0]
        if not undrafted:
            return None
        undrafted.sort(key=lambda p: parse_salary(p.get('Salary')))
        player_id = undrafted[0].get('id')

    player = next((p for p in players if str(p.get('id')) == str(player_id)), None)
    if not player:
        return None

    pick_num = meta['current_pick']
    player['team_id'] = team_id

    # two-way players bring their other record along
    bonus = maybe_add_twin_fb(player, players, team, pick_num)

    with open(draft_path, "w", encoding="utf-8") as f:
        json.dump(players, f, indent=2)

    meta['current_pick'] += 1
    meta['current_team_id'] = get_next_team_id(meta)
    next_team = get_team_by_id(meta, meta['current_team_id'])

    # football players use 'name' (defense/special) instead of FirstName/LastName
    player_name = player.get('name') or f"{player.get('FirstName', '')} {player.get('LastName', '')}".strip()

    entry = {
        "pick":            pick_num,
        "team_id":         team_id,
        "team":            team['team_name'],
        "player":          player_name,
        "pos":             player.get('short_pos') or player.get('Positions', ''),
        "id":              str(player_id),
        "next_team":       next_team['team_name'] if next_team else '',
        "next_team_type":  next_team['type'] if next_team else '',
        "auto_picked":     team['type'] == 'human',
    }
    append_to_log(log_path, entry)
    if bonus:
        append_to_log(log_path, bonus)
    save_football_meta(draftname, meta)

    return {**entry, 'next_pick': meta['current_pick'], 'bonus': bonus}


def run_ai_picks_fb(draftname):
    key = (draftname, 'fb')
    if key in AI_LOOPS:
        return
    AI_LOOPS.add(key)
    try:
        while key in RUNNING_DRAFTS:
            # nobody is watching (tab closed or mid-refresh): hold here instead of picking.
            # If a viewer comes back, picking resumes; if not, pause_if_still_empty() pauses
            # the draft, which ends this loop.
            if viewer_count(key) == 0:
                socketio.sleep(0.5)
                continue

            meta = load_football_meta(draftname)
            team = get_team_by_id(meta, meta['current_team_id'])
            if not team or team['type'] != 'ai':
                break

            entry = make_ai_pick_fb(draftname)
            if entry is None:
                break

            socketio.emit('pick_made', entry, to=draft_room(draftname, 'fb'))

            if is_draft_complete(load_football_meta(draftname), 'fb'):
                socketio.emit('draft_complete', {'draftname': draftname}, to=draft_room(draftname, 'fb'))
                break

            socketio.sleep(1.5)
    finally:
        AI_LOOPS.discard(key)

# ------ AI CALLS (HOCKEY) --------

def make_ai_pick_hk(draftname):
    """
    PURPOSE:
        Make ONE pick for whichever hockey team is on the clock (an AI team, or a human whose clock ran
        out): ask ai_select_hk, fall back to a simple rule if it finds nobody, save the pick, move the
        draft to the next team.

    ARGUMENTS:
        draftname (str) -- the draft's name.

    CALLED BY:
        - routes.py: run_ai_picks_hk (AI teams) and handle_skip_pick (a human's clock ran out).

    RETURNS:
        dict | None -- the pick-log entry (plus "next_pick"), or None if no pick could be made
                       (draft over, team missing, or nobody left).
    """
    roster_slots = list(HK_ROSTER_SLOTS)
    draft_path = Path("drafts") / f"{draftname}_hk.json"
    log_path   = Path("drafts") / f"{draftname}_hk_log.json"

    meta    = load_hockey_meta(draftname)
    team_id = meta['current_team_id']
    team    = get_team_by_id(meta, team_id)
    if not team:
        return None
    if meta['current_pick'] > meta['num_teams'] * len(roster_slots):
        return None

    with open(draft_path, "r", encoding="utf-8") as f:
        players = json.load(f)
    with open(log_path, "r", encoding="utf-8") as f:
        log = json.load(f)

    team_picks         = [e for e in log if e['team_id'] == team_id]
    round_num          = (meta['current_pick'] - 1) // meta['num_teams'] + 1
    cap                = meta.get('cap')
    salary_cap_enabled = parse_salary(cap) > 0

    try:
        player_id = ai_select_hk(team, roster_slots, team_picks, players, round_num, cap, salary_cap_enabled,
                                 num_teams=meta['num_teams'])
    except Exception:
        traceback.print_exc()           # a bad stat value in the data shouldn't stop the draft
        player_id = None

    if player_id is None:
        # Fallback: the best-paid undrafted player who fits an open slot; failing that, anybody.
        print(f">>> HK AI fallback: {team['team_name']} at pick {meta['current_pick']}")
        open_labels = open_position_lottery_hk(roster_slots, team_picks)
        undrafted = [p for p in players if p.get('team_id', 0) == 0]
        fits = [p for p in undrafted if any(can_fill_hk(p, l) for l in open_labels)] or undrafted
        if not fits:
            return None
        fits.sort(key=lambda p: (-parse_salary(p.get('Salary')), random.random()))
        player_id = fits[0].get('id')

    player = next((p for p in players if str(p.get('id')) == str(player_id)), None)
    if not player:
        return None

    pick_num = meta['current_pick']
    player['team_id'] = team_id
    with open(draft_path, "w", encoding="utf-8") as f:
        json.dump(players, f, indent=2)

    meta['current_pick'] += 1
    meta['current_team_id'] = get_next_team_id(meta)
    next_team = get_team_by_id(meta, meta['current_team_id'])

    entry = {
        "pick":            pick_num,
        "team_id":         team_id,
        "team":            team['team_name'],
        "player":          f"{player.get('FirstName', '')} {player.get('LastName', '')}".strip(),
        "pos":             player.get('short_pos') or player.get('Pos', ''),
        "id":              str(player_id),
        "next_team":       next_team['team_name'] if next_team else '',
        "next_team_type":  next_team['type'] if next_team else '',
        "auto_picked":     team['type'] == 'human',
    }
    append_to_log(log_path, entry)
    save_hockey_meta(draftname, meta)
    return {**entry, 'next_pick': meta['current_pick']}


def run_ai_picks_hk(draftname):
    """
    PURPOSE:
        The hockey AI loop: while the draft is running and an AI team is on the clock, make its pick,
        announce it, wait 1.5 seconds, repeat. Stops at a human's turn, a pause, or the end.
        (Same as run_ai_picks_bk.)

    ARGUMENTS:
        draftname (str) -- the draft's name.

    CALLED BY:
        - routes.py: handle_make_pick, handle_skip_pick, handle_start_draft (as a background task).

    RETURNS:
        None.
    """
    key = (draftname, 'hk')
    if key in AI_LOOPS:
        return                              # a loop is already running for this draft
    AI_LOOPS.add(key)
    try:
        while key in RUNNING_DRAFTS:
            if viewer_count(key) == 0:      # nobody watching: wait instead of drafting unseen
                socketio.sleep(0.5)
                continue

            meta = load_hockey_meta(draftname)
            team = get_team_by_id(meta, meta['current_team_id'])
            if not team or team['type'] != 'ai':
                break

            entry = make_ai_pick_hk(draftname)
            if entry is None:
                break

            socketio.emit('pick_made', entry, to=draft_room(draftname, 'hk'))

            if is_draft_complete(load_hockey_meta(draftname), 'hk'):
                socketio.emit('draft_complete', {'draftname': draftname}, to=draft_room(draftname, 'hk'))
                break

            socketio.sleep(1.5)
    finally:
        AI_LOOPS.discard(key)

ROSTER_SIZE = {'bb': 25, 'bk': 12, 'fb': 13, 'hk': len(HK_ROSTER_SLOTS)}
BK_ROSTER_SLOTS = ["C", "F", "F", "G", "G", "UT", "UT", "UT", "UT", "UT", "UT", "Def"]
BB_ROSTER_SLOTS = ["C", "C", "1B", "2B", "SS", "3B", "LF", "CF", "RF",
                   "UT", "UT", "UT", "UT", "UT", "UT",
                   "S", "S", "S", "S", "S",
                   "R", "R", "R", "R", "R"]
FB_ROSTER_SLOTS = ["QB", "QB", "HB", "HB", "FB", "TE", "TE",
                   "WR", "WR", "WR", "WR", "Def", "Special"]
BASE_SLOTS = {'bb': BB_ROSTER_SLOTS, 'bk': BK_ROSTER_SLOTS, 'fb': FB_ROSTER_SLOTS, 'hk': HK_ROSTER_SLOTS}

RUNNING_DRAFTS = set()   # {(draftname, sport), ...}  drafts that are currently live
AI_LOOPS       = set()   # {(draftname, sport), ...}  prevents duplicate AI loops

# ------ DRAFT ROOMS + VIEWERS -------
# Every draft page joins a Socket.IO "room" named after its draft (see handle_request_sync).
# All draft events are sent only to that room, so a baseball draft's picks never land on a
# basketball board in another tab.
#
# VIEWERS tracks which browser connections (sids) are watching which draft. When the last
# viewer of a running draft leaves, we wait a short grace period (so a page refresh doesn't
# count) and then pause it, so abandoned drafts stop making AI picks in the background.
VIEWERS        = {}      # {sid: (draftname, sport)}
VIEWERS_LOCK   = threading.Lock()
EMPTY_PAUSE_SECONDS = 15


def draft_room(draftname, sport):
    """The Socket.IO room name for one draft, e.g. 'bb:MyLeague'."""
    return f"{sport}:{draftname}"


def viewer_count(key):
    """How many open connections are watching this (draftname, sport)."""
    with VIEWERS_LOCK:
        return sum(1 for k in VIEWERS.values() if k == key)


def pause_if_still_empty(draftname, sport):
    """Background task: after the grace period, pause the draft if nobody came back."""
    socketio.sleep(EMPTY_PAUSE_SECONDS)
    key = (draftname, sport)
    if viewer_count(key) == 0 and key in RUNNING_DRAFTS:
        RUNNING_DRAFTS.discard(key)   # the AI loop checks this each pick and stops on its own
        print(f"[ultimatedraft] auto-paused {sport}:{draftname} (no viewers)")

def is_draft_complete(meta, sport):
    return meta['current_pick'] > meta['num_teams'] * ROSTER_SIZE[sport]

def roster_labels_bb(players):
    """{player id: 'Cal Ripken (R)'}: full name plus batting hand (hitters) or throwing hand (pitchers)."""
    out = {}
    for p in players:
        name = f"{p.get('FirstName') or ''} {p.get('LastName') or ''}".strip()
        raw = p.get("Bats") if p.get("kind") == "hitter" else p.get("Throws")
        hand = str(raw or "").strip()[:1].upper()
        if name:
            out[str(p.get("id"))] = f"{name} ({hand})" if hand else name
    return out


def maybe_add_twin_bb(player, players, team, pick_num, log_path):
    """If the drafted player has a two-way twin, assign the twin to the same team.
    Returns the bonus log entry (not yet written to the log), or None."""
    twin_id = twin_map_for('bb', players).get(str(player.get('id')))
    if not twin_id:
        return None

    twin = next((p for p in players if str(p.get('id')) == twin_id), None)
    if not twin or twin.get('team_id', 0) != 0:
        return None            # twin isn't in this pool, or is already taken

    twin['team_id'] = team['team_id']
    return {
        "pick":     pick_num,  # same pick number as the main pick
        "team_id":  team['team_id'],
        "team":     team['team_name'],
        "player":   f"{twin.get('FirstName')} {twin.get('LastName')}",
        "pos":      twin.get('short_pos') or twin.get('Pos', ''),
        "id":       str(twin_id),
        "is_bonus": True,
    }

def read_cap(form):
    """Returns the salary cap as a clean number string, or '' for no cap."""
    raw = (form.get("cap") or "").strip()
    if raw.lower() == "yes":
        raw = (form.get("cap_amount") or "").strip()
    raw = raw.replace("$", "").replace(",", "")
    return raw if parse_salary(raw) > 0 else ""

def read_berserker(form):
    """True when the setup page's Berserker option is switched on."""
    return str(form.get("berserker", "")).strip().lower() in ("yes", "on", "true", "1")


@main.app_context_processor
def inject_berserker():
    """Every template can use {{ berserker }}; the confirm pages use it to pass the choice along as a hidden field."""
    return {"berserker": read_berserker(request.form) if has_request_context() else False}


@main.route("/log_export/<sport>/<draftname>")
def log_export(sport, draftname):
    if sport not in ("bb", "bk", "fb", "hk"):
        abort(404)
    if Path(draftname).name != draftname:
        abort(400, "Bad draft name.")
    if not (Path("drafts") / f"{draftname}_{sport}_log.json").exists():
        abort(404, "Draft log not found.")

    text = build_log_text(draftname, sport)
    buf = io.BytesIO(text.encode("utf-8-sig"))     # BOM so Notepad shows accents and dashes correctly
    return send_file(
        buf,
        as_attachment=True,
        download_name=f"{draftname}_{sport}_draft_log.txt",
        mimetype="text/plain",
    )

def maybe_add_twin_fb(player, players, team, pick_num):
    """Football two-way players (QB/WR, HB/TE, HB/WR): drafting one record drafts the other too.
    Returns the bonus log entry (not yet written to the log), or None."""
    twin_id = twin_map_for('fb', players).get(str(player.get('id')))
    if not twin_id:
        return None

    twin = next((p for p in players if str(p.get('id')) == twin_id), None)
    if not twin or twin.get('team_id', 0) != 0:
        return None            # twin isn't in this pool, or is already taken

    twin['team_id'] = team['team_id']
    return {
        "pick":     pick_num,  # same pick number as the main pick
        "team_id":  team['team_id'],
        "team":     team['team_name'],
        "player":   f"{twin.get('FirstName', '')} {twin.get('LastName', '')}".strip(),
        "pos":      twin.get('short_pos') or twin.get('Positions', ''),
        "id":       str(twin_id),
        "is_bonus": True,
    }

def _money(v):
    return f"${abs(v):,.0f}"


def human_cap_warning(sport, cap, team_id, log_path, players, player, num_teams=1):
    """Text of a salary-cap warning for this human pick, or None if the pick is fine.
    (num_teams is only used by hockey, whose checker plans for every team competing for cheap players.)"""
    if parse_salary(cap) <= 0:
        return None

    with open(log_path, "r", encoding="utf-8") as f:
        team_picks = [e for e in json.load(f) if e['team_id'] == team_id]
    slots = list(BASE_SLOTS[sport]) + ["FLEX"] * sum(1 for e in team_picks if e.get('is_bonus'))

    if sport == 'hk':
        checker = make_cap_checker_hk(slots, team_picks, players, team_id, cap, num_teams, safety=1.0)
    else:
        checker = make_cap_checker(sport, slots, team_picks, players, team_id, cap, safety=1.0)
    w = checker.warning(player)
    if not w:
        return None

    name = player.get('name') or f"{player.get('FirstName', '')} {player.get('LastName', '')}".strip()
    if w['level'] == 'over':
        return f"Drafting {name} would put you {_money(w['left'])} OVER the salary cap."
    if w['level'] == 'short':
        return (f"After {name} you'd have {_money(w['left'])} left for your last {w['slots']} slot(s), "
                f"but the cheapest players still available to fill them add up to {_money(w['reserve'])}. "
                f"You wouldn't be able to stay under the cap.")
    return (f"Careful: after {name} you'd have {_money(w['left'])} left for your last {w['slots']} slot(s), "
            f"and the cheapest players still available cost {_money(w['reserve'])}. "
            f"That leaves almost no room.")

CAP_EASE   = 1.35       # suggested cap = roster size x average salary x this (higher = easier)
_CAP_CACHE = {}


def _round2(v):
    """Round to 2 significant figures, e.g. 117,562,500 -> 120,000,000."""
    v = int(v)
    if v < 100:
        return v
    mag = 10 ** (len(str(v)) - 2)
    return int(round(v / mag) * mag)


def suggested_cap(sport):
    if sport in _CAP_CACHE:
        return _CAP_CACHE[sport]
    try:
        if sport == 'bb':
            groups = [load_hitters_json(), load_pitchers_json()]
        elif sport == 'bk':
            groups = [load_basketball_json(), load_basketball_defense_json()]
        elif sport == 'hk':
            groups = [load_hockey_skaters_json(), load_hockey_goalies_json()]
        else:
            groups = [load_football_passing_json(), load_football_rushing_json(),
                      load_football_receiving_json(), load_football_def_ol_json(),
                      load_football_special_json()]
        salaries = [s for g in groups for s in (salary_of(p) for p in g.values()) if s > 0]
    except Exception:
        return 0                      # data not reachable right now: no suggestion (and not cached)
    if not salaries:
        return 0
    result = _round2(ROSTER_SIZE[sport] * (sum(salaries) / len(salaries)) * CAP_EASE)
    _CAP_CACHE[sport] = result
    return result


def cap_choices(sport):
    base = suggested_cap(sport)
    if not base:
        return 0, []
    return base, [("Tight", _round2(base * 0.8)), ("Suggested", base), ("Loose", _round2(base * 1.25))]

def drafted_urls(source, key):
    """{player id: reference URL} for players already on a team (for the roster panel links).
    source is the player list, or the path to the saved draft file."""
    if isinstance(source, (str, Path)):
        with open(source, "r", encoding="utf-8") as f:
            source = json.load(f)
    return {str(p.get("id")): p.get(key) for p in source if p.get("team_id", 0) != 0 and p.get(key)}

@main.route("/twin_check/<sport>")
def twin_check(sport):
    """Open /twin_check/bb or /twin_check/fb to see how each listed two-way name matches up in your data."""
    if sport == "bb":
        players = load_baseball("full", 8)
    elif sport == "fb":
        players = load_football("full", 8)
    else:
        abort(404)
    lines = twin_report(sport, players) + ["", "Duplicate-ID check on the JSON files:"] + duplicate_id_report(sport)
    return "\n".join(lines), 200, {"Content-Type": "text/plain; charset=utf-8"}

# ------ SOCKET IO CALLS -------

@socketio.on('make_pick')
def handle_make_pick(data):
    draftname = data['draftname']
    player_id = str(data['player_id'])
    sport     = data.get('sport', 'bb')

    # load correct meta and draft file based on sport
    if sport == 'bb':
        meta       = load_baseball_meta(draftname)
        draft_path = Path("drafts") / f"{draftname}_bb.json"
        log_path   = Path("drafts") / f"{draftname}_bb_log.json"
    elif sport == 'bk':
        meta       = load_basketball_meta(draftname)
        draft_path = Path("drafts") / f"{draftname}_bk.json"
        log_path   = Path("drafts") / f"{draftname}_bk_log.json"
    elif sport == 'fb':
        meta       = load_football_meta(draftname)
        draft_path = Path("drafts") / f"{draftname}_fb.json"
        log_path   = Path("drafts") / f"{draftname}_fb_log.json"
    elif sport == 'hk':
        meta       = load_hockey_meta(draftname)
        draft_path = Path("drafts") / f"{draftname}_hk.json"
        log_path   = Path("drafts") / f"{draftname}_hk_log.json"
    else:
        emit('pick_error', {'message': f'Unknown sport: {sport}'})
        return

    # draft already over
    if is_draft_complete(meta, sport):
        emit('pick_error', {'message': 'The draft is over'})
        return

    # draft is paused / not started
    if (draftname, sport) not in RUNNING_DRAFTS:
        emit('pick_error', {'message': 'The draft is paused. Hit Start/Resume first.'})
        return

    # pull state from meta
    team_id  = meta['current_team_id']
    team     = get_team_by_id(meta, team_id)
    pick_num = meta['current_pick']

    # only humans pick through this handler
    if team['type'] != 'human':
        emit('pick_error', {'message': 'It is not your turn'})
        return

    # load players
    with open(draft_path, "r", encoding="utf-8") as f:
        players = json.load(f)

    # validate player
    player = next((p for p in players if str(p.get("id")) == player_id), None)
    if not player:
        emit('pick_error', {'message': 'Player not found'})
        return
    if player.get('team_id', 0) != 0:
        emit('pick_error', {'message': 'Player already drafted'})
        return

    # basketball roster rules: one defense, and the other 11 slots are for players
    if sport == 'bk':
        with open(log_path, "r", encoding="utf-8") as f:
            mine = [e for e in json.load(f) if e['team_id'] == team_id]
        has_def = any(e.get('pos') == 'DEF' for e in mine)
        if player.get('kind') == 'defense' and has_def:
            emit('pick_error', {'message': 'Your roster already has a defense.'})
            return
        if player.get('kind') != 'defense' and len(mine) - (1 if has_def else 0) >= len(BK_ROSTER_SLOTS) - 1:
            emit('pick_error', {'message': 'Your player slots are full. Only the defense slot is left.'})
            return

    # hockey roster rules: a pick needs an open slot of his own position or an open bench slot.
    # (Only enforced while somebody who DOES fit is still available, so a team is never stuck,
    # e.g. when every goalie is gone and only a G slot is left.)
    if sport == 'hk':
        with open(log_path, "r", encoding="utf-8") as f:
            mine = [e for e in json.load(f) if e['team_id'] == team_id]
        open_labels = open_position_lottery_hk(HK_ROSTER_SLOTS, mine)
        if not any(can_fill_hk(player, l) for l in open_labels):
            someone_fits = any(
                p.get('team_id', 0) == 0 and any(can_fill_hk(p, l) for l in open_labels) for p in players
            )
            if someone_fits:
                need = ", ".join(sorted(set(open_labels)))
                emit('pick_error', {'message': f"No open slot for a {player.get('short_pos', '')}. You still need: {need}."})
                return

    # salary cap: warn (once) if this pick could leave the team unable to finish its roster under the cap
    if not data.get('confirmed'):
        warning = human_cap_warning(sport, meta.get('cap'), team_id, log_path, players, player,
                                    num_teams=meta.get('num_teams', 1))
        if warning:
            emit('cap_warning', {'player_id': player_id, 'message': warning})
            return

    # assign player to team
    player['team_id'] = team_id

    # two-way players bring their other record along
    bonus = None
    if sport == 'bb':
        bonus = maybe_add_twin_bb(player, players, team, pick_num, log_path)
    elif sport == 'fb':
        bonus = maybe_add_twin_fb(player, players, team, pick_num)

    with open(draft_path, "w", encoding="utf-8") as f:
        json.dump(players, f, indent=2)

    # advance the pick counter
    meta['current_pick'] += 1
    meta['current_team_id'] = get_next_team_id(meta)
    next_team = get_team_by_id(meta, meta['current_team_id'])

    # football lines / special teams and basketball defenses use 'name' instead of FirstName/LastName
    player_name = player.get('name') or f"{player.get('FirstName', '')} {player.get('LastName', '')}".strip()

    entry = {
        "pick":           pick_num,
        "team_id":        team_id,
        "team":           team['team_name'],
        "player":         player_name,
        "pos":            player.get('short_pos') or player.get('Pos', ''),
        "id":             player_id,
        "next_team":      next_team['team_name'],
        "next_team_type": next_team['type']
    }
    append_to_log(log_path, entry)
    if bonus:
        append_to_log(log_path, bonus)

    # save meta
    if sport == 'bb':
        save_baseball_meta(draftname, meta)
    elif sport == 'bk':
        save_basketball_meta(draftname, meta)
    elif sport == 'fb':
        save_football_meta(draftname, meta)
    elif sport == 'hk':
        save_hockey_meta(draftname, meta)

    # the live event also carries the real next pick number and the bonus entry
    payload = {**entry, 'next_pick': meta['current_pick'], 'bonus': bonus}
    socketio.emit('pick_made', payload, to=draft_room(draftname, sport))

    # that was the last pick: announce it and don't start any more AI picks
    if is_draft_complete(meta, sport):
        socketio.emit('draft_complete', {'draftname': draftname}, to=draft_room(draftname, sport))
        return

    if next_team['type'] == 'ai':
        if sport == 'bb':
            socketio.start_background_task(run_ai_picks_bb, draftname)
        elif sport == 'bk':
            socketio.start_background_task(run_ai_picks_bk, draftname)
        elif sport == 'fb':
            socketio.start_background_task(run_ai_picks_fb, draftname)
        elif sport == 'hk':
            socketio.start_background_task(run_ai_picks_hk, draftname)

@socketio.on('skip_pick')
def handle_skip_pick(data):
    draftname = data['draftname']
    sport     = data.get('sport', 'bb')

    # ignore timeouts when the draft is paused
    if (draftname, sport) not in RUNNING_DRAFTS:
        return

    if sport == 'bb':
        entry = make_ai_pick_bb(draftname)
        if entry is None:
            return

        socketio.emit('pick_made', entry, to=draft_room(draftname, sport))

        meta = load_baseball_meta(draftname)
        if is_draft_complete(meta, 'bb'):
            socketio.emit('draft_complete', {'draftname': draftname}, to=draft_room(draftname, sport))
            return

        next_team = get_team_by_id(meta, meta['current_team_id'])
        if next_team and next_team['type'] == 'ai':
            socketio.start_background_task(run_ai_picks_bb, draftname)
        return

    elif sport == 'bk':
        entry = make_ai_pick_bk(draftname)
        if entry is None:
            return

        socketio.emit('pick_made', entry, to=draft_room(draftname, sport))

        meta = load_basketball_meta(draftname)
        if is_draft_complete(meta, 'bk'):
            socketio.emit('draft_complete', {'draftname': draftname}, to=draft_room(draftname, sport))
            return

        next_team = get_team_by_id(meta, meta['current_team_id'])
        if next_team and next_team['type'] == 'ai':
            socketio.start_background_task(run_ai_picks_bk, draftname)
        return

    elif sport == 'fb':
        entry = make_ai_pick_fb(draftname)
        if entry is None:
            return

        socketio.emit('pick_made', entry, to=draft_room(draftname, sport))

        meta = load_football_meta(draftname)
        if is_draft_complete(meta, 'fb'):
            socketio.emit('draft_complete', {'draftname': draftname}, to=draft_room(draftname, sport))
            return

        next_team = get_team_by_id(meta, meta['current_team_id'])
        if next_team and next_team['type'] == 'ai':
            socketio.start_background_task(run_ai_picks_fb, draftname)
        return

    elif sport == 'hk':
        entry = make_ai_pick_hk(draftname)
        if entry is None:
            return

        socketio.emit('pick_made', entry, to=draft_room(draftname, sport))

        meta = load_hockey_meta(draftname)
        if is_draft_complete(meta, 'hk'):
            socketio.emit('draft_complete', {'draftname': draftname}, to=draft_room(draftname, sport))
            return

        next_team = get_team_by_id(meta, meta['current_team_id'])
        if next_team and next_team['type'] == 'ai':
            socketio.start_background_task(run_ai_picks_hk, draftname)
        return

    else:
        return



@socketio.on('request_sync')
def handle_request_sync(data):
    draftname = data['draftname']
    sport     = data.get('sport', 'bb')

    if sport == 'bb':
        meta     = load_baseball_meta(draftname)
        log_path = Path("drafts") / f"{draftname}_bb_log.json"
    elif sport == 'bk':
        meta     = load_basketball_meta(draftname)
        log_path = Path("drafts") / f"{draftname}_bk_log.json"
    elif sport == 'fb':
        meta     = load_football_meta(draftname)
        log_path = Path("drafts") / f"{draftname}_fb_log.json"
    elif sport == 'hk':
        meta     = load_hockey_meta(draftname)
        log_path = Path("drafts") / f"{draftname}_hk_log.json"
    else:
        return

    # put this connection in the draft's room so it only hears this draft's events
    join_room(draft_room(draftname, sport))
    with VIEWERS_LOCK:
        VIEWERS[request.sid] = (draftname, sport)

    with open(log_path, "r", encoding="utf-8") as f:
        log = json.load(f)

    current_team = get_team_by_id(meta, meta['current_team_id'])

    emit('full_sync', {
        'log': log,
        'current_team': current_team['team_name'] if current_team else '',
        'current_team_type': current_team['type'] if current_team else 'human',
        'running': (draftname, sport) in RUNNING_DRAFTS,
        'complete': is_draft_complete(meta, sport),
        'current_pick': meta['current_pick'],
    })

META_LOADERS = {'bb': load_baseball_meta, 'bk': load_basketball_meta, 'fb': load_football_meta, 'hk': load_hockey_meta}
AI_RUNNERS   = {'bb': run_ai_picks_bb,    'bk': run_ai_picks_bk,      'fb': run_ai_picks_fb,   'hk': run_ai_picks_hk}


@socketio.on('start_draft')
def handle_start_draft(data):
    draftname = data['draftname']
    sport     = data.get('sport', 'bb')
    if sport not in META_LOADERS:
        return

    meta = META_LOADERS[sport](draftname)
    if is_draft_complete(meta, sport):
        socketio.emit('draft_complete', {'draftname': draftname}, to=draft_room(draftname, sport))
        return

    RUNNING_DRAFTS.add((draftname, sport))
    socketio.emit('draft_state', {'draftname': draftname, 'running': True}, to=draft_room(draftname, sport))

    # if an AI team is on the clock, get it picking
    team = get_team_by_id(meta, meta['current_team_id'])
    if team and team['type'] == 'ai':
        socketio.start_background_task(AI_RUNNERS[sport], draftname)


@socketio.on('disconnect')
def handle_disconnect(*args):
    """A browser tab closed or lost its connection. Socket.IO removes it from its rooms on
    its own; we forget it as a viewer and schedule an auto-pause check if it was the last one."""
    with VIEWERS_LOCK:
        key = VIEWERS.pop(request.sid, None)
    if key and key in RUNNING_DRAFTS and viewer_count(key) == 0:
        socketio.start_background_task(pause_if_still_empty, *key)


@socketio.on('pause_draft')
def handle_pause_draft(data):
    draftname = data['draftname']
    sport     = data.get('sport', 'bb')
    RUNNING_DRAFTS.discard((draftname, sport))
    socketio.emit('draft_state', {'draftname': draftname, 'running': False}, to=draft_room(draftname, sport))