# Choice fields on any ATS form

Source: adapted from AIHawk (feder-cr/Jobs_Applier_AI_Agent_AIHawk, MIT; see THIRD_PARTY_NOTICES.md), rewritten for this plugin's rules. Not yet confirmed on a live run by this plugin: correct anything that proves wrong.

A field that makes you choose is one of five kinds. Read it first (snapshot or HTML) and tell them apart by what takes the focus.

1. **Native `<select>`:** select the option by value or label. Clicking it is wasted.
2. **Listbox:** a div or button showing "--" or "Select One". Click to open, read the options (named by `aria-controls` or `aria-owns`, or the element that appeared), click yours.
3. **Typeahead:** an editable input that filters rows as you type. Type the answer's words, then pick the row that matches exactly, else the one that starts with it, else the one that contains it. `scripts/jobhunt_answers.py` picks the option the same way when the options are known.
4. **Radio or checkbox drawn as a menu:** the real input is hidden and a div takes the click, for example `div[role="radio"]:has(input[name="Q_1"][value="true"])`.
5. **Tag field:** one input that keeps several values; add one, press Enter, read the tags back.

Always read the field back after choosing: a click that "succeeded" often leaves it empty.

If a click lands on something else, do not repeat it. With the list open, press ArrowDown and Enter on the highlighted row, or read the row's box and click its centre.

After three failed tries on one field, stop. Optional: leave it. Required: return `blocked` and name the field.

Never answer a choice the profile and saved answers do not support. Demographic and self-identification choices get the "decline" or "prefer not to say" option.
