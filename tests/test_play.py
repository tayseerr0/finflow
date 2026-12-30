"""A person in one consumer's place: replayed answers, hidden future and matching engines."""
import json
from random import Random

import pytest
from fastapi.testclient import TestClient

import api
from economy import FULL, Settings, advise, simulate
from langgraph_auction import run_auction
from local_auction import run_local_auction
from play import PLAYER, Finished, play

GAME = Settings(fishers=2, consumers=6, days=7, catch_min=4, catch_max=6)


def finish(config, choose, auction=run_local_auction, finished=None):
    """Play a whole game, asking choose(question, day) for each letter."""
    answers = ""
    while True:
        result = play(config, answers, auction, finished=finished)
        if not result["question"]:
            return answers, result
        answers += choose(result["question"], result["days"][-1])


def dice(seed):
    rng = Random(seed)
    return lambda question, day: rng.choice("BWWWSD" if question["safe_tonight"] else "BBW")


def test_both_engines_give_the_same_game():
    answers, result = finish(GAME, dice(1))
    assert play(GAME, answers, run_auction) == result
    finished = Finished()
    for end in range(0, len(answers), 9):
        assert play(GAME, answers[:end], run_auction, finished=finished) == play(GAME, answers[:end], run_local_auction)


def test_answers_like_the_computer_give_the_computers_game():
    def like_computer(offer, buyer):
        return advise(offer, buyer)["action"]
    letters = []

    def spy(offer, buyer):
        reply = advise(offer, buyer)
        if buyer["merchant_id"] == PLAYER and offer["price"] <= buyer["budget"]:
            letters.append(reply["action"][0])
        return reply
    days = list(simulate(GAME, auction=run_local_auction, agents=lambda market: spy))
    result = play(GAME, "".join(letters), run_local_auction)
    assert result["question"] is None
    assert [day["people"] for day in result["days"]] == [day["people"] for day in days]
    assert result["computer"] == days[-1]["people"][PLAYER - 1]


def test_a_question_hides_what_comes_next():
    seen = 0

    def check(question, day):
        nonlocal seen
        seen += 1
        assert day["open"] and not {"people", "fleet", "meals", "deaths", "alive", "spoiled"} & set(day)
        lot = day["lots"][-1]
        assert lot["product"] == question["product"] and lot["winner"] is lot["price"] is None
        assert len(lot["prices"]) == question["round"] == len(lot["rounds"]) + 1
        assert all("open" not in earlier for earlier in day["lots"][:-1])
        return dice(seen)(question, day)
    finish(GAME, check)
    assert seen > 30


def test_more_answers_never_change_what_was_shown():
    answers, _ = finish(GAME, dice(3))
    for end in range(len(answers)):
        before, after = (play(GAME, answers[:n], run_local_auction)["days"] for n in (end, end + 1))
        *whole, cut = before
        assert after[:len(whole)] == whole
        *lots, asked = cut["lots"]
        later = after[len(whole)]["lots"]
        assert later[:len(lots)] == lots
        assert later[len(lots)]["rounds"][:len(asked["rounds"])] == asked["rounds"]


def test_skip_and_done_stop_the_questions():
    first = play(GAME, "", run_local_auction)["question"]
    skipped = play(GAME, "S", run_local_auction)["question"]
    assert skipped["product"] == first["product"] + 1 and skipped["round"] == 1
    left = play(GAME, "D", run_local_auction)
    assert [day["day"] for day in left["days"]] == [1, 2]
    bids = [bid for lot in left["days"][0]["lots"] for bids in lot["rounds"] for bid in bids if bid["id"] == PLAYER]
    assert {bid["action"] for bid in bids} == {"WAIT"}


def test_never_buying_ends_in_death_and_the_market_goes_on():
    answers, result = finish(GAME, lambda question, day: "D")
    player = result["days"][-1]["people"][PLAYER - 1]
    # Food falls by 2 a night from 3, so the second night is the last.
    assert FULL == 3 and player["death"] == 2 and answers == "DD"
    assert len(result["days"]) == GAME.days


def test_only_new_days_are_sent():
    assert [day["day"] for day in play(GAME, "D", run_local_auction, known=1)["days"]] == [2]


@pytest.mark.parametrize("answers, known", [("X", 0), (None, 0), ("B" * 1501, 0), ("DDD", 0), ("", -1), ("", "1")])
def test_invalid_answers_are_refused(answers, known):
    with pytest.raises(ValueError):
        play(GAME, answers, run_local_auction, known)


def test_the_server_plays_and_validates():
    base = "http://127.0.0.1:8787"
    config = {"fishers": 2, "consumers": 6, "days": 7, "catch_min": 4, "catch_max": 6}
    with TestClient(api.create_app(), base_url=base) as client:
        reply = client.post("/play", json={"config": config, "answers": "DWB", "known": 1})
        assert reply.json() == json.loads(json.dumps(play(GAME, "DWB", run_auction, 1)))
        assert client.post("/play", json={"config": config, "answers": "?"}).status_code == 422
        assert client.post("/play", json={"answers": ""}).status_code == 422
        assert client.post("/play", json={"config": {**config, "policy": "gemini"}, "answers": ""}).status_code == 422
        assert client.post("/play", json={"config": config, "answers": ""},
                           headers={"Origin": "https://example.com"}).status_code == 403
