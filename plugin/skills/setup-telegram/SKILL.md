---
name: setup-telegram
description: Links the user's own Telegram bot so scheduled runs send a summary and each new draft, and read Skip taps, NEW rewrites and /status, /jobs, /help at the next run. Approving stays on the panel. Use when the user says "set up Telegram", "approve from Telegram", "connect my Telegram bot", "turn off Telegram", or cannot find Telegram on the panel. No server or deploy; answers come at each run.
---

# Set up Telegram

Telegram mode shows the user drafted replies, referral asks and outreach messages on their phone, and lets them skip
or rewrite one. Approving stays on the panel: the panel shows who a draft goes to and any attachment, and approval
there is the one step the plugin's guard never lets Claude write, so nothing an agent does can turn into a send. It runs
inside the scheduled hunt: at the start of each run the hunt reads what the user tapped or typed in their bot chat,
and at the end it sends a one-line summary and the new drafts. Nothing runs between runs, so set the expectation
that answers arrive at the next scheduled run.

The bot token is a credential, so it never goes through chat, the panel or a log. The user enters it in a terminal
on their own computer, where it is stored in a private file. Claude never asks for it, types it or reads the file.

The panel is where the user sees and controls it: the Telegram card in Settings shows whether a bot is linked (and
its public username), the setup steps with the exact command for their computer, and why the token is not typed
there. The switch (`telegramMode`) sits just above the card. Each run refreshes the card from `jobhunt_telegram.py status`.
Every run reads the panel, so a token saved there would land in every run; that is why the card has no token field.

## Steps

1. Check `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_telegram.py status`. If it says `configured`, tell the user it
   is already linked and offer to turn it off instead (step 4).
2. Point the user to the Telegram card in Settings, which shows these steps and the exact command once a run has
   filled it in, or give them in plain words:
   1. In Telegram, open @BotFather, send `/newbot`, pick a name and a username ending in `bot`. BotFather replies
      with a token. Keep that chat private.
   2. In a terminal on this computer, run
      the `setupCommand` that `status` prints (it holds the real plugin folder, and the Telegram folder when
      `JOBHUNT_TELEGRAM_DIR` is set), paste the token when asked (it is hidden while typing), then send the bot `/start` with the
      short code the terminal shows, within three minutes, and confirm the name it shows. The bot replies "Linked."
   Explain that only that one private chat is listened to; messages from anyone else are ignored.
3. When the user says it is done, check `status` again and tell them what happens at each run: a summary line, each
   new draft with a Skip button, a reply starting with NEW: and the full new text replaces the draft (it then waits
   on the panel), and `/status`, `/jobs` and `/help` are answered. If they asked to approve from Telegram, say plainly
   that approving stays on the panel, and why: Telegram shows only the text, not who it goes to, and a tap recorded
   on this computer could be faked by a script, which the panel's approval cannot.
4. To pause it, tell the user to set Telegram to `off` in Settings and press Save settings; runs then skip
   it. To unlink it completely, tell the user to delete the `telegram` folder under `~/.claude/job-hunt-autopilot/` (or the
   folder in `JOBHUNT_TELEGRAM_DIR`) and, if they like, the bot in @BotFather with `/deletebot`. Runs then skip
   Telegram.

## Rules

- Never ask for, paste, print or store the token yourself, and never put it in the panel or a scheduled prompt.
- Never send a Telegram message outside a hunt run's `notify` step, and never to any chat but the linked one.
- Telegram never approves a draft. A Skip or a NEW: rewrite counts only while the draft still has the text that was
  shown; otherwise it is not used and the draft waits again.
