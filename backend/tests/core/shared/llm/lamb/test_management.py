"""Creating, updating and checking assistants through LAMB's creator API."""

import json
from dataclasses import replace

import httpx
import pytest

from core.shared.llm.infra.lamb.assistants import GENERAL
from core.shared.llm.infra.lamb.management import (
    PROMPT_TEMPLATE,
    AssistantManager,
    AssistantSpec,
    LambApiError,
    PublishedAssistant,
    assistants,
    differences,
)

GUARD = AssistantSpec("guard", "Vigila.", "small")
HELD = PublishedAssistant(7, "6_calcul_guard", "Vigila.", PROMPT_TEMPLATE, GUARD.metadata(), published=True)


class FakeLamb:
    """The creator API of one account that already has another person's assistant."""

    def __init__(self) -> None:
        self.stored: dict[int, dict] = {1: {"id": 1, "name": "6_un_altre"}}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        action, _, number = request.url.path.removeprefix("/creator/assistant/").partition("/")
        body = json.loads(request.content) if request.content else {}
        match action:
            case "get_assistants":
                offset, limit = int(request.url.params["offset"]), int(request.url.params["limit"])
                page = [{"id": a["id"], "name": a["name"]} for a in self.stored.values()][offset : offset + limit]
                return httpx.Response(200, json={"assistants": page, "total_count": len(self.stored)})
            case "get_assistant":
                assert int(number) != 1, "another assistant was read"
                return httpx.Response(200, json=self.stored[int(number)])
            case "create_assistant":
                new = max(self.stored) + 1
                self.stored[new] = {**body, "id": new, "name": f"6_{body['name']}", "published": False}
                return httpx.Response(200, json={"assistant_id": new})
            case "update_assistant":
                self.stored[int(number)] |= body
            case "publish":
                self.stored[int(number)]["published"] = body["publish_status"]
            case _:
                return httpx.Response(404, text="no such action")
        return httpx.Response(200, json={})


def _manager(lamb: FakeLamb) -> AssistantManager:
    return AssistantManager(
        httpx.Client(base_url="https://lamb.example", transport=httpx.MockTransport(lamb)), "calcul_"
    )


def test_a_created_assistant_is_published_and_holds_its_spec() -> None:
    lamb = FakeLamb()
    _manager(lamb).save(GUARD, None)
    assert differences(GUARD, _manager(lamb).held()["guard"]) == []


def test_an_update_keeps_the_name_lamb_gave_and_the_number() -> None:
    lamb = FakeLamb()
    manager = _manager(lamb)
    manager.save(GUARD, None)
    before = manager.held()["guard"]
    edited = replace(GUARD, system_prompt="Vigila més.", model="large")
    manager.save(edited, before)
    after = manager.held()["guard"]
    assert differences(edited, after) == []
    assert (after.id, after.full_name) == (before.id, before.full_name)


def test_every_page_of_the_account_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("core.shared.llm.infra.lamb.management.PAGE", 2)
    manager = _manager(FakeLamb())
    names = ["a", "b", "c", "d"]
    for name in names:
        manager.save(replace(GUARD, name=name), None)
    assert sorted(manager.held()) == names


@pytest.mark.parametrize(
    ("held", "found"),
    [
        (HELD, []),
        (None, ["missing"]),
        (replace(HELD, system_prompt="editat a la web"), ["system_prompt"]),
        (replace(HELD, prompt_template="{context} {user_input}"), ["prompt_template"]),
        (replace(HELD, published=False), ["published"]),
        (replace(HELD, metadata={**HELD.metadata, "llm": "large"}), ["llm"]),
        (replace(HELD, metadata={**HELD.metadata, "capabilities": {"vision": True}}), ["capabilities"]),
    ],
)
def test_a_difference_is_named(held: PublishedAssistant | None, found: list[str]) -> None:
    assert differences(GUARD, held) == found


def test_the_setting_finds_each_assistant_by_its_prompt() -> None:
    specs = [AssistantSpec(GENERAL, "", "large", reads_images=True), GUARD]
    setting = assistants(specs, {"guard": HELD, GENERAL: replace(HELD, id=9)})
    assert setting.general == 9 and setting.holding("Vigila.") == 7


def test_two_assistants_with_one_name_stop_everything() -> None:
    lamb = FakeLamb()
    lamb.stored |= {7: {"id": 7, "name": "6_calcul_guard"}, 8: {"id": 8, "name": "77_calcul_guard"}}
    with pytest.raises(LambApiError, match="two assistants are called calcul_guard"):
        _manager(lamb).held()


def test_a_refusal_says_what_lamb_answered() -> None:
    http = httpx.Client(
        base_url="https://lamb.example",
        transport=httpx.MockTransport(lambda _: httpx.Response(401, text="expired token")),
    )
    with pytest.raises(LambApiError, match="401 expired token"):
        AssistantManager(http, "calcul_").held()
