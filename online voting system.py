from dataclasses import asdict
from flask import Flask, jsonify, redirect, render_template, request, url_for
from smart_voting_system import SmartVotingSystem

app = Flask(__name__, static_folder="static", template_folder="templates")
system = SmartVotingSystem()
system.finished = False
for candidate_id in ["ADMK", "DMK", "BJP", "COG", "TVK", "NOTA"]:
    system.add_candidate(candidate_id, candidate_id)


def _validate_voter_id(voter_id: str) -> None:
    if len(voter_id) != 8 or not voter_id.isdigit():
        raise ValueError("Voter ID must be exactly 8 digits.")


def _make_state() -> dict:
    return {
        "voters": [asdict(v) for v in system.voters.values()],
        "candidates": [asdict(c) for c in system.candidates.values()],
        "ballots": [asdict(b) for b in system.ballots],
        "election_open": system.election_open,
        "finished": system.finished,
        "tally": system.tally_votes(),
        "winners": [asdict(w) for w in system.get_winner()],
        "ballot_chain_valid": system.verify_chain(),
    }


def _results_payload() -> dict:
    tally = system.tally_votes()
    sorted_results = sorted(tally.items(), key=lambda item: item[1], reverse=True)
    return {
        "results": [{"candidate_id": cid, "votes": count} for cid, count in sorted_results],
        "winners": [asdict(w) for w in system.get_winner()],
        "ballots": [
            {
                "voter_id": ballot.voter_id,
                "candidate_name": system.candidates[ballot.candidate_id].name,
                "timestamp": ballot.timestamp,
            }
            for ballot in system.ballots
        ],
    }


@app.route("/")
def index():
    return redirect(url_for("page1"))


@app.route("/page1")
def page1():
    return render_template("page1.html")


@app.route("/page2")
def page2():
    if not system.election_open:
        return redirect(url_for("page1"))
    return render_template("page2.html")


@app.route("/page3")
def page3():
    return render_template("page3.html")


@app.route("/state")
def state():
    return jsonify(_make_state())


def _json_response(success: bool, message: str, data: dict = None, status: int = 200):
    payload = {"success": success, "message": message}
    if data is not None:
        payload["data"] = data
    return jsonify(payload), status


@app.route("/start-election", methods=["POST"])
def start_election():
    payload = request.get_json(force=True)
    password = payload.get("password", "")
    if password != "2026":
        return _json_response(False, "Incorrect start election password.", status=400)
    try:
        system.start_election()
        system.finished = False
    except RuntimeError as exc:
        return _json_response(False, str(exc), status=400)
    return _json_response(True, "Election started.")


@app.route("/finish-election", methods=["POST"])
def finish_election():
    payload = request.get_json(force=True)
    password = payload.get("password", "")
    if password != "2029":
        return _json_response(False, "Incorrect finish election password.", status=400)
    if not system.election_open and not system.finished:
        return _json_response(False, "Election is not active.", status=400)
    try:
        system.close_election()
    except RuntimeError:
        pass
    system.finished = True
    return _json_response(True, "Election finished.", _results_payload())


@app.route("/register-voter", methods=["POST"])
def register_voter():
    if not system.election_open:
        return _json_response(False, "Start election first before registering voters.", status=400)
    payload = request.get_json(force=True)
    try:
        voter_id = payload["id"].strip()
        _validate_voter_id(voter_id)
        voter_name = payload["name"].strip()
        if not voter_name.isalpha():
            raise ValueError("Voter name must contain only alphabet characters.")
        voter = system.register_voter(voter_id, voter_name, payload["secret_key"].strip())
    except (KeyError, AttributeError):
        return _json_response(False, "Missing voter fields.", status=400)
    except ValueError as exc:
        return _json_response(False, str(exc), status=400)

    return _json_response(True, "Voter registered successfully.", {"voter": asdict(voter)})


@app.route("/cast-vote", methods=["POST"])
def cast_vote():
    if not system.election_open:
        return _json_response(False, "Voting is not active.", status=400)
    payload = request.get_json(force=True)
    try:
        ballot = system.cast_vote(
            payload["voter_id"].strip(),
            payload["secret_key"].strip(),
            payload["candidate_id"].strip(),
        )
    except (KeyError, AttributeError):
        return _json_response(False, "Missing vote fields.", status=400)
    except ValueError as exc:
        return _json_response(False, str(exc), status=400)
    except RuntimeError as exc:
        return _json_response(False, str(exc), status=400)

    return _json_response(True, "Vote cast successfully.", {"ballot": asdict(ballot)})


@app.route("/results")
def results():
    return jsonify(_results_payload())


if __name__ == "__main__":
    app.run(debug=True)
