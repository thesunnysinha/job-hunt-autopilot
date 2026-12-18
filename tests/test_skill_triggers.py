"""Each trigger phrase a user says leads to one skill, and the main phrases lead to the right one."""
import re
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / "plugin" / "skills"


def frontmatter(skill):
    text = (SKILLS / skill / "SKILL.md").read_text()
    head = text.split("---\n")[1]
    fields = dict(line.split(": ", 1) for line in head.strip().splitlines())
    return fields


def phrases(description):
    return {p.lower().strip(" .,") for p in re.findall(r'"([^"]+)"', description)}


def model_skills():
    out = {}
    for path in sorted(SKILLS.glob("*/SKILL.md")):
        fields = frontmatter(path.parent.name)
        if fields.get("disable-model-invocation") == "true":
            continue
        out[path.parent.name] = phrases(fields["description"])
    return out


def owner(phrase):
    return [name for name, said in model_skills().items() if phrase in said]


def test_no_phrase_is_claimed_by_two_skills():
    seen = {}
    for name, said in model_skills().items():
        for phrase in said:
            seen.setdefault(phrase, []).append(name)
    shared = {p: names for p, names in seen.items() if len(names) > 1}
    assert not shared, shared


def test_run_the_hunt_goes_to_the_pipeline_not_the_fallback():
    assert owner("run the hunt") == ["run-pipeline"]
    assert owner("do a pass") == ["run-pipeline"]


def test_the_quick_start_phrase_has_an_owner():
    # README Quick start step 3 tells a new user to say this.
    assert owner("set up my job hunt") == ["setup-dashboard"]
    assert owner("start job hunt") == ["setup-dashboard"]


def test_only_the_pipeline_claims_the_scheduled_start():
    claims = [n for n in model_skills() if "scheduled" in frontmatter(n)["description"]
              and "run starts" in frontmatter(n)["description"]]
    assert claims == ["run-pipeline"]


def test_readme_phrases_have_owners():
    readme = (SKILLS.parents[1] / "README.md").read_text()
    for phrase in re.findall(r'\*\*Say "([^"]+)"', readme) + re.findall(r'say "([^"]+)"', readme):
        if phrase.lower() in {"stop the hunt", "update the plugin", "run the hunt", "set up my job hunt"}:
            assert owner(phrase.lower()), phrase
