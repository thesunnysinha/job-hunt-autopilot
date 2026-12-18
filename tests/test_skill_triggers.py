"""Each trigger phrase a user says leads to one skill, and the main phrases lead to the right one."""
import re
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / "plugin" / "skills"


def frontmatter(skill):
    text = (SKILLS / skill / "SKILL.md").read_text()
    head = text.split("---\n")[1]
    fields = {}
    for line in head.strip().splitlines():
        if ": " in line and not line.startswith(" "):
            key, value = line.split(": ", 1)
            fields[key] = value.strip().strip("'\"") if key != "description" else value.strip()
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


def test_no_phrase_sits_inside_another_skills_phrase():
    # "apply on all platforms" next to "apply on all platforms now" would send one ask to two skills.
    claims = [(p, n) for n, said in model_skills().items() for p in said]
    clashes = [(a, b) for a, na in claims for b, nb in claims
               if na != nb and a != b and re.search(rf"\b{re.escape(a)}\b", b)]
    assert not clashes, clashes


def test_a_whole_run_goes_to_the_pipeline_not_the_fallback():
    for phrase in ("run the hunt", "do a pass", "apply on my platforms", "apply on all platforms", "continue the hunt",
                   "apply to jobs for me"):
        assert owner(phrase) == ["run-pipeline"], phrase


def test_the_quick_start_phrase_has_an_owner():
    # README Quick start step 3 tells a new user to say this.
    assert owner("set up my job hunt") == ["setup-dashboard"]
    assert owner("start job hunt") == ["setup-dashboard"]
    # A returning user says it too, so the description must not limit it to a first setup.
    assert "no dashboard yet" not in frontmatter("setup-dashboard")["description"]


def test_only_the_pipeline_claims_the_scheduled_start():
    claims = [n for n in model_skills() if "schedul" in frontmatter(n)["description"].lower()
              and "start" in frontmatter(n)["description"].lower()]
    assert "run-pipeline" in claims
    assert "run-platforms" not in claims
    assert "schedul" not in frontmatter("run-platforms")["description"].lower()


def test_readme_phrases_have_owners():
    readme = (SKILLS.parents[1] / "README.md").read_text()
    said = re.findall(r'[Ss]ay "([^"]+)"', readme)
    assert "set up my job hunt" in said
    for phrase in said:
        assert len(owner(phrase.lower().strip(" .,"))) == 1, phrase
