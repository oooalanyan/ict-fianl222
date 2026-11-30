"""
================================================================================
tournament_bracket.py - Inter-School Chinese Chess Knockout System (Backend)
HKDSE ICT SBA Option C

System Architecture & Design Highlights:
1. 2-Tier Nested Dictionary:
   Stores each participant's name, school, and seed status as:
   `players[player_id] = {"name": ..., "school": ..., "is_seed": ...}`.
2. School Separation (Upper / Lower Half):
   When a school enters two players, they are split into opposite halves
   (Upper Half and Lower Half) to prevent same-school matchups before the final.
3. Seed Balancing & Bye Allocation:
   Computes the smallest power of 2 >= total players, assigns Byes to seeded
   players first, and distributes top seeds across separate quarters.
4. Sorting (Bubble Sort):
   Sorts players by seed priority, school name, or player name.
5. Validation, State Persistence & Binary Search:
   Validates unique integer player_ids, boolean is_seed values, and max 2 players
   per school; saves semi-finalists as next round seeds; supports O(log N)
   binary_search() player lookup for rank, round, and opponent.
================================================================================
"""

import sys
import os
import csv
import json
import random
import io
import html

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stdin, "reconfigure"):
    sys.stdin.reconfigure(encoding="utf-8")

CSV_FILE = "participants_sample.csv"
STATE_FILE = "tournament_state.json"


def parse_csv_rows(reader):
    """
    Parse and validate CSV rows into a 2-tier nested dictionary.
    """
    required_cols = ["player_id", "name", "school", "is_seed"]
    if reader.fieldnames is None:
        raise ValueError("CSV file is empty or missing header row.")

    clean_headers = []
    for h in reader.fieldnames:
        if h is not None:
            clean_headers.append(h.strip())
    for col in required_cols:
        if col not in clean_headers:
            raise ValueError(f"Missing required CSV column: {col}")

    players = {}
    row_num = 1
    for row in reader:
        row_num = row_num + 1

        raw_pid = row.get("player_id")
        if raw_pid is None or not raw_pid.strip():
            raise ValueError(f"Row {row_num}: player_id cannot be empty.")
        try:
            pid = int(raw_pid.strip())
        except ValueError:
            raise ValueError(f"Row {row_num}: invalid integer player_id '{raw_pid.strip()}'.")

        if pid in players:
            raise ValueError(f"Duplicate player_id found: {pid}")

        raw_name = row.get("name")
        if raw_name is None or not raw_name.strip():
            raise ValueError(f"Row {row_num}: name cannot be empty for player_id {pid}.")
        name = raw_name.strip()

        raw_school = row.get("school")
        if raw_school is None or not raw_school.strip():
            raise ValueError(f"Row {row_num}: school cannot be empty for player_id {pid}.")
        school = raw_school.strip()

        raw_seed = row.get("is_seed")
        if raw_seed is None:
            raise ValueError(f"Row {row_num}: is_seed cannot be empty for player_id {pid}.")
        seed_raw = raw_seed.strip().lower()
        if seed_raw == "true":
            is_seed_flag = True
        elif seed_raw == "false":
            is_seed_flag = False
        else:
            raise ValueError(
                f"Invalid is_seed value '{raw_seed.strip()}' for player_id {pid}. Must be True or False."
            )

        players[pid] = {
            "name": name,
            "school": school,
            "is_seed": is_seed_flag
        }

    if len(players) < 2:
        raise ValueError("At least 2 players are required to build a tournament.")

    return players


def read_csv_text(csv_text):
    """
    Parse and validate CSV content directly from a text string.
    """
    clean_text = csv_text.lstrip("\ufeff")
    f = io.StringIO(clean_text)
    reader = csv.DictReader(f)
    return parse_csv_rows(reader)


def read_csv(filename=CSV_FILE):
    """
    Read participants from CSV file using utf-8-sig encoding.
    """
    with open(filename, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        return parse_csv_rows(reader)


def save_csv(players, next_seed_ids=None, filename=CSV_FILE):
    """
    Write players back to CSV, updating seed flags if next_seed_ids is provided.
    """
    raw_ids = []
    for k in players.keys():
        raw_ids.append(int(k))
    sorted_ids = sorted(raw_ids)

    with open(filename, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["player_id", "name", "school", "is_seed"])

        for pid in sorted_ids:
            if pid in players:
                p = players[pid]
            else:
                p = players[str(pid)]

            if next_seed_ids is not None:
                if pid in next_seed_ids:
                    is_seed = True
                else:
                    is_seed = False
            else:
                is_seed = p["is_seed"]

            if is_seed:
                seed_text = "True"
            else:
                seed_text = "False"

            writer.writerow([pid, p["name"], p["school"], seed_text])


def sort_players(players):
    """
    Bubble sort player IDs by seed priority first, then school name ascending.
    """
    ids = []
    for k in players.keys():
        ids.append(int(k))

    n = len(ids)
    for i in range(n):
        for j in range(0, n - i - 1):
            id1 = ids[j]
            id2 = ids[j + 1]
            swap = False

            if players[id1]["is_seed"] == False and players[id2]["is_seed"] == True:
                swap = True
            elif players[id1]["is_seed"] == players[id2]["is_seed"]:
                if players[id1]["school"] > players[id2]["school"]:
                    swap = True

            if swap:
                temp = ids[j]
                ids[j] = ids[j + 1]
                ids[j + 1] = temp
    return ids


def build_tournament(players):
    """
    Build the single-elimination tournament bracket tree with school separation,
    seed balancing, and Bye allocation.
    """
    ids = []
    for k in players.keys():
        ids.append(int(k))

    total = len(ids)
    size = 2
    while size < total:
        size = size * 2

    half_size = size // 2
    needed_upper = (total + 1) // 2

    schools = {}
    for pid in ids:
        sch = players[pid]["school"]
        if sch not in schools:
            schools[sch] = []
        schools[sch].append(pid)

    upper_ids = []
    lower_ids = []
    mixed_pairs = []
    singles = []

    for sch in schools:
        pids = schools[sch]
        if len(pids) > 2:
            raise ValueError(
                f"School '{sch}' has {len(pids)} players. Each school can register at most two players."
            )
        elif len(pids) == 2:
            p1_seed = players[pids[0]]["is_seed"]
            p2_seed = players[pids[1]]["is_seed"]

            if p1_seed == p2_seed:
                random.shuffle(pids)
                upper_ids.append(pids[0])
                lower_ids.append(pids[1])
            else:
                if p1_seed:
                    mixed_pairs.append((pids[0], pids[1]))
                else:
                    mixed_pairs.append((pids[1], pids[0]))
        else:
            for x in pids:
                singles.append(x)

    random.shuffle(mixed_pairs)
    for pair in mixed_pairs:
        seed_pid = pair[0]
        normal_pid = pair[1]

        up_seeds = 0
        for i in upper_ids:
            if players[i]["is_seed"]:
                up_seeds = up_seeds + 1

        low_seeds = 0
        for i in lower_ids:
            if players[i]["is_seed"]:
                low_seeds = low_seeds + 1

        if up_seeds < low_seeds:
            upper_ids.append(seed_pid)
            lower_ids.append(normal_pid)
        elif up_seeds > low_seeds:
            lower_ids.append(seed_pid)
            upper_ids.append(normal_pid)
        else:
            if random.choice([True, False]):
                upper_ids.append(seed_pid)
                lower_ids.append(normal_pid)
            else:
                lower_ids.append(seed_pid)
                upper_ids.append(normal_pid)

    seeds = []
    normals = []
    for i in singles:
        if players[i]["is_seed"]:
            seeds.append(i)
        else:
            normals.append(i)

    random.shuffle(seeds)
    random.shuffle(normals)

    ordered_singles = seeds + normals
    for pid in ordered_singles:
        up_seeds = 0
        for i in upper_ids:
            if players[i]["is_seed"]:
                up_seeds = up_seeds + 1

        low_seeds = 0
        for i in lower_ids:
            if players[i]["is_seed"]:
                low_seeds = low_seeds + 1

        if players[pid]["is_seed"] and up_seeds > low_seeds and len(lower_ids) < (total - needed_upper):
            lower_ids.append(pid)
        elif len(upper_ids) < needed_upper:
            upper_ids.append(pid)
        else:
            lower_ids.append(pid)

    def make_half(pids):
        m_count = max(1, half_size // 2)
        s_list = []
        n_list = []
        for i in pids:
            if players[i]["is_seed"]:
                s_list.append(i)
            else:
                n_list.append(i)

        random.shuffle(s_list)
        random.shuffle(n_list)
        ordered = s_list + n_list

        matches = []
        for i in range(m_count):
            matches.append({"p1": None, "p2": None, "win": None})

        for i in range(m_count):
            if i < len(ordered):
                matches[i]["p1"] = ordered[i]

        pos = m_count
        for i in range(m_count - 1, -1, -1):
            if pos < len(ordered):
                matches[i]["p2"] = ordered[pos]
                pos += 1
            else:
                matches[i]["win"] = matches[i]["p1"]

        if m_count > 2:
            temp = matches[1]
            matches[1] = matches[m_count - 1]
            matches[m_count - 1] = temp
        return matches

    rounds = [make_half(upper_ids) + make_half(lower_ids)]

    cur_count = len(rounds[0])
    while cur_count > 1:
        cur_count = cur_count // 2
        next_round = []
        for i in range(cur_count):
            next_round.append({"p1": None, "p2": None, "win": None})
        rounds.append(next_round)

    sync_rounds(players, rounds)
    return {"size": size, "players": players, "rounds": rounds}


def sync_rounds(players, rounds):
    """
    Propagate winners across rounds and update CSV seeds when the Grand Final finishes.
    """
    for r in range(1, len(rounds)):
        for m in range(len(rounds[r])):
            rounds[r][m]["p1"] = rounds[r - 1][m * 2]["win"]
            rounds[r][m]["p2"] = rounds[r - 1][m * 2 + 1]["win"]

            if rounds[r][m]["win"] != rounds[r][m]["p1"] and rounds[r][m]["win"] != rounds[r][m]["p2"]:
                rounds[r][m]["win"] = None

    final_match = rounds[-1][0]
    if len(rounds) >= 2:
        semi_round = rounds[-2]
    else:
        semi_round = rounds[0]

    if final_match["win"] is not None:
        next_seeds = []
        for sm in semi_round:
            if sm["p1"] is not None:
                next_seeds.append(int(sm["p1"]))
            if sm["p2"] is not None:
                next_seeds.append(int(sm["p2"]))
        save_csv(players, next_seeds)


def build_ui_response(state):
    """
    Build JSON payload containing info_html, bracket_html, and sorted players list.
    """
    players = state["players"]
    rounds = state["rounds"]
    size = state["size"]
    total = len(players)

    raw_keys = []
    for x in players.keys():
        raw_keys.append(int(x))
    sorted_keys = sorted(raw_keys)

    seed_names = []
    for k in sorted_keys:
        if str(k) in players:
            p = players[str(k)]
        else:
            p = players[k]
        if p["is_seed"]:
            seed_names.append(f"#{k} {p['name']}")

    if seed_names:
        seeds_str = ", ".join(seed_names)
    else:
        seeds_str = "None"

    info_html = f"<b>Players:</b> {total} | <b>Bracket Size:</b> {size} | <b>Byes:</b> {size - total} | <b>Current Seeds:</b> {seeds_str}"

    def make_btn(r, m, pid, is_slot2):
        match = rounds[r][m]
        if pid is None:
            if r == 0 and is_slot2:
                txt = "[ BYE ]"
            else:
                txt = "Waiting..."
            return f'<button class="p-btn" disabled>{txt}</button>'

        if str(pid) in players:
            p = players[str(pid)]
        else:
            p = players[pid]

        if match["win"] == pid:
            win_cls = " win"
            win_tag = " [WIN]"
        else:
            win_cls = ""
            win_tag = ""

        if p["is_seed"]:
            seed_tag = " [SEED]"
        else:
            seed_tag = ""

        return f'<button class="p-btn{win_cls}" data-player-id="{pid}" data-round="{r}" data-match="{m}" onclick="pickWinner({r},{m},{pid})">#{pid} {p["name"]}{seed_tag}{win_tag}<br><small>{p["school"]}</small></button>'

    bracket_html = ""
    num_rounds = len(rounds)

    for r in range(num_rounds):
        if r == num_rounds - 1:
            round_name = "Grand Final"
        elif r == num_rounds - 2:
            round_name = "Semi-Finals"
        else:
            round_name = f"Round {r + 1}"

        bracket_html += '<div class="col">'
        for m in range(len(rounds[r])):
            if len(rounds[r]) == 1:
                match_label = f"Match {m + 1} {round_name}"
            elif m < len(rounds[r]) // 2:
                match_label = f"Upper Half - Match {m + 1} {round_name}"
            else:
                match_label = f"Lower Half - Match {m + 1} {round_name}"

            b1 = make_btn(r, m, rounds[r][m]["p1"], False)
            b2 = make_btn(r, m, rounds[r][m]["p2"], True)
            bracket_html += f'<div class="match" data-round="{r}" data-match="{m}"><div><small>{match_label}</small></div>{b1}{b2}</div>'
        bracket_html += "</div>"

    champ_id = rounds[-1][0]["win"]
    if champ_id is not None:
        if str(champ_id) in players:
            cp = players[str(champ_id)]
        else:
            cp = players[champ_id]
        champ_html = f"#{champ_id} {cp['name']}<br><small>{cp['school']}</small>"
    else:
        champ_html = "&nbsp;"

    bracket_html += f'<div class="col"><div class="match"><div><small>Champion</small></div><div><b>{champ_html}</b></div></div></div>'

    return {
        "info_html": info_html,
        "bracket_html": bracket_html,
        "players": sort_players_by_name(players),
    }


def _get_player_obj(players, pid):
    if str(pid) in players:
        return players[str(pid)]
    return players[pid]


def sort_players_by_name(players):
    """
    Bubble sort players alphabetically by name for binary_search().
    """
    records = []
    for k in players.keys():
        pid = int(k)
        p = _get_player_obj(players, pid)
        records.append({
            "player_id": pid,
            "name": p["name"],
            "school": p["school"],
            "is_seed": p["is_seed"],
        })

    n = len(records)
    for i in range(n):
        for j in range(0, n - i - 1):
            k1 = (records[j]["name"].lower(), records[j]["player_id"])
            k2 = (records[j + 1]["name"].lower(), records[j + 1]["player_id"])
            if k1 > k2:
                records[j], records[j + 1] = records[j + 1], records[j]
    return records


def sort_players_by_id(players):
    """
    Sort players by integer player_id ascending for ID-based binary_search().
    """
    records = []
    for k in players.keys():
        pid = int(k)
        p = _get_player_obj(players, pid)
        records.append({
            "player_id": pid,
            "name": p["name"],
            "school": p["school"],
            "is_seed": p["is_seed"],
        })
    records.sort(key=lambda rec: rec["player_id"])
    return records


def binary_search(sorted_records, target_value, key_field="name"):
    """
    Standard O(log N) binary search over a sorted collection of player records.
    """
    low = 0
    high = len(sorted_records) - 1
    steps = []
    step_num = 0

    if key_field == "player_id":
        target_cmp = int(target_value)
        target_display = f"ID #{target_cmp}"
    else:
        target_cmp = str(target_value).strip().lower()
        target_display = str(target_value).strip()

    found_record = None
    found_index = -1

    while low <= high:
        step_num += 1
        mid = (low + high) // 2
        mid_rec = sorted_records[mid]

        if key_field == "player_id":
            mid_cmp = mid_rec["player_id"]
            mid_display = f"#{mid_cmp} {mid_rec['name']}"
        else:
            mid_cmp = mid_rec["name"].lower()
            mid_display = mid_rec["name"]

        if mid_cmp == target_cmp:
            steps.append({
                "step": step_num,
                "low": low,
                "high": high,
                "mid": mid,
                "mid_label": mid_display,
                "mid_player_id": mid_rec["player_id"],
                "action": "found",
                "message": f'Check the middle value: "{mid_display}". Target found!',
            })
            found_record = mid_rec
            found_index = mid
            break
        elif mid_cmp < target_cmp:
            steps.append({
                "step": step_num,
                "low": low,
                "high": high,
                "mid": mid,
                "mid_label": mid_display,
                "mid_player_id": mid_rec["player_id"],
                "action": "discard_left",
                "message": f'Check the middle value: "{mid_display}". "{target_display}" is larger, so discard the left half.',
            })
            low = mid + 1
        else:
            steps.append({
                "step": step_num,
                "low": low,
                "high": high,
                "mid": mid,
                "mid_label": mid_display,
                "mid_player_id": mid_rec["player_id"],
                "action": "discard_right",
                "message": f'Check the middle value: "{mid_display}". "{target_display}" is smaller, so discard the right half.',
            })
            high = mid - 1

    return found_record, found_index, steps


def get_player_tournament_status(state, pid):
    """
    Determine a player's current rank/standing, active or eliminated round, and opponent.
    """
    players = state["players"]
    rounds = state["rounds"]
    num_rounds = len(rounds)

    def get_round_name(r):
        if r == num_rounds - 1:
            return "Grand Final"
        elif r == num_rounds - 2:
            return "Semi-Finals"
        return f"Round {r + 1}"

    latest_r = -1
    latest_m = -1
    latest_match = None
    had_bye_round1 = False

    for r in range(num_rounds):
        for m in range(len(rounds[r])):
            match = rounds[r][m]
            if match["p1"] == pid or match["p2"] == pid:
                if r == 0 and match["p2"] is None and match["win"] == pid:
                    had_bye_round1 = True
                latest_r = r
                latest_m = m
                latest_match = match

    if latest_match is None:
        return {
            "status": "unscheduled",
            "rank_en": "Not in bracket",
            "round_en": "N/A",
            "match_label": "N/A",
            "opponent": {"player_id": None, "label": "None"},
            "round_index": -1,
            "match_index": -1,
            "had_bye": False,
        }

    r = latest_r
    m = latest_m
    match = latest_match
    round_name = get_round_name(r)
    num_matches = len(rounds[r])
    bracket_tier = num_matches * 2

    if num_matches == 1:
        half_label = "Grand Final"
    elif m < num_matches // 2:
        half_label = f"Upper Half - Match {m + 1}"
    else:
        half_label = f"Lower Half - Match {m + 1}"

    if r == num_rounds - 1 and match["win"] == pid:
        status = "champion"
        rank_en = "1st Place (Champion)"
        round_en = "Grand Final (Champion)"
    elif match["win"] is not None and match["win"] != pid:
        status = "eliminated"
        if r == num_rounds - 1:
            rank_en = "2nd Place (Runner-up)"
        elif r == num_rounds - 2:
            rank_en = "Tied 3rd-4th Place (Top 4)"
        else:
            low_rank = num_matches + 1
            rank_en = f"Tied {low_rank}-{bracket_tier} (Top {bracket_tier})"
        round_en = f"{round_name} (Eliminated)"
    else:
        status = "active"
        if r == num_rounds - 1:
            rank_en = "Top 2 (Finalist)"
        elif r == num_rounds - 2:
            rank_en = "Top 4 (Semi-Finalist)"
        else:
            rank_en = f"Top {bracket_tier} (Active in {round_name})"
        round_en = f"Round {r + 1} ({round_name})" if round_name != f"Round {r + 1}" else round_name

    opp_id = match["p2"] if match["p1"] == pid else match["p1"]
    if opp_id is not None:
        op = _get_player_obj(players, opp_id)
        opp_seed = " [SEED]" if op["is_seed"] else ""
        opponent = {
            "player_id": int(opp_id),
            "name": op["name"],
            "school": op["school"],
            "is_seed": op["is_seed"],
            "label": f"#{opp_id} {op['name']}{opp_seed} — {op['school']}",
        }
    else:
        if r == 0:
            opponent = {
                "player_id": None,
                "label": "[ BYE ] (Automatic advancement)",
            }
        else:
            feeder_idx = (m * 2 + 1) if match["p1"] == pid else (m * 2)
            feeder = rounds[r - 1][feeder_idx]
            if feeder["p1"] is not None and feeder["p2"] is not None:
                fp1 = _get_player_obj(players, feeder["p1"])
                fp2 = _get_player_obj(players, feeder["p2"])
                label_en = f"Waiting for winner of #{feeder['p1']} {fp1['name']} vs #{feeder['p2']} {fp2['name']}"
            else:
                label_en = "Waiting for previous round match winner"
            opponent = {
                "player_id": None,
                "label": label_en,
            }

    return {
        "status": status,
        "rank_en": rank_en,
        "round_en": round_en,
        "match_label": f"{half_label} ({round_name})",
        "opponent": opponent,
        "round_index": r,
        "match_index": m,
        "had_bye": had_bye_round1,
    }


def search_player_response(state, raw_query):
    """
    Search for a player by name (or #ID) using binary_search() and return their
    record along with tournament rank, current round, and opponent.
    """
    query = (raw_query or "").strip()
    players = state["players"]
    sorted_by_name = sort_players_by_name(players)

    if not query:
        return {
            "ok": False,
            "error": "Please enter a player name to search.",
            "query": query,
            "sorted_collection": sorted_by_name,
            "steps": [],
            "suggestions": [],
        }

    id_query = query[1:] if query.startswith("#") else query
    if id_query.isdigit():
        sorted_by_id = sort_players_by_id(players)
        found_rec, found_idx, steps = binary_search(sorted_by_id, int(id_query), key_field="player_id")
        if found_rec is not None:
            return {
                "ok": True,
                "found": True,
                "search_mode": "player_id",
                "query": query,
                "target_label": f"ID #{found_rec['player_id']} ({found_rec['name']})",
                "sorted_collection": sorted_by_id,
                "found_index": found_idx,
                "steps": steps,
                "player": found_rec,
                "tournament_status": get_player_tournament_status(state, found_rec["player_id"]),
                "suggestions": [],
            }
        return {
            "ok": True,
            "found": False,
            "search_mode": "player_id",
            "query": query,
            "target_label": f"ID #{id_query}",
            "sorted_collection": sorted_by_id,
            "found_index": -1,
            "steps": steps,
            "player": None,
            "tournament_status": None,
            "suggestions": [],
        }

    found_rec, found_idx, steps = binary_search(sorted_by_name, query, key_field="name")
    resolved_from = None

    suggestions = []
    if found_rec is None:
        q_lower = query.lower()
        partial_matches = [rec for rec in sorted_by_name if q_lower in rec["name"].lower()]
        if len(partial_matches) == 1:
            resolved_from = query
            found_rec, found_idx, steps = binary_search(sorted_by_name, partial_matches[0]["name"], key_field="name")
        else:
            suggestions = partial_matches[:8]

    if found_rec is not None:
        return {
            "ok": True,
            "found": True,
            "search_mode": "name",
            "query": found_rec["name"],
            "resolved_from": resolved_from,
            "target_label": found_rec["name"],
            "sorted_collection": sorted_by_name,
            "found_index": found_idx,
            "steps": steps,
            "player": found_rec,
            "tournament_status": get_player_tournament_status(state, found_rec["player_id"]),
            "suggestions": [],
        }

    return {
        "ok": True,
        "found": False,
        "search_mode": "name",
        "query": query,
        "resolved_from": None,
        "target_label": query,
        "sorted_collection": sorted_by_name,
        "found_index": -1,
        "steps": steps,
        "player": None,
        "tournament_status": None,
        "suggestions": suggestions,
    }


def make_error_response(err_msg):
    """
    Build a JSON error payload while preserving the existing bracket if valid.
    """
    safe_msg = html.escape(str(err_msg))
    info_html = f"<b>Validation Error:</b> {safe_msg}"
    bracket_html = ""
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                prev_state = json.load(f)
            prev_ui = build_ui_response(prev_state)
            bracket_html = prev_ui["bracket_html"]
        except Exception:
            bracket_html = ""
    return {"info_html": info_html, "bracket_html": bracket_html}


if __name__ == "__main__":
    if len(sys.argv) > 1:
        cmd = sys.argv[1]
    else:
        cmd = "init"

    if cmd == "import":
        csv_content = sys.stdin.read()
        if not csv_content.strip():
            print(json.dumps(make_error_response("Uploaded CSV file is empty.")))
            sys.exit(0)
        try:
            players = read_csv_text(csv_content)
            state = build_tournament(players)
            with open(CSV_FILE, "w", encoding="utf-8-sig") as f:
                f.write(csv_content.lstrip("\ufeff"))
            with open(STATE_FILE, "w", encoding="utf-8") as f:
                json.dump(state, f)
            print(json.dumps(build_ui_response(state)))
        except (ValueError, KeyError) as e:
            print(json.dumps(make_error_response(e)))
        sys.exit(0)

    if cmd == "export":
        with open(CSV_FILE, "r", encoding="utf-8-sig") as f:
            sys.stdout.write(f.read())
        sys.exit(0)

    if cmd == "search":
        if not os.path.exists(STATE_FILE):
            players = read_csv()
            state = build_tournament(players)
            with open(STATE_FILE, "w", encoding="utf-8") as f:
                json.dump(state, f)
        else:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                state = json.load(f)
        query = sys.argv[2] if len(sys.argv) > 2 else sys.stdin.read()
        print(json.dumps(search_player_response(state, query), ensure_ascii=False))
        sys.exit(0)

    if cmd == "init" or not os.path.exists(STATE_FILE):
        try:
            players = read_csv()
            state = build_tournament(players)
            with open(STATE_FILE, "w", encoding="utf-8") as f:
                json.dump(state, f)
            print(json.dumps(build_ui_response(state)))
        except (ValueError, KeyError) as e:
            print(json.dumps(make_error_response(e)))

    elif cmd == "win":
        r = int(sys.argv[2])
        m = int(sys.argv[3])
        pid = int(sys.argv[4])
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            state = json.load(f)
        match = state["rounds"][r][m]
        if match["p1"] is not None and match["p2"] is not None:
            match["win"] = pid
            sync_rounds(state["players"], state["rounds"])
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f)
        print(json.dumps(build_ui_response(state)))
