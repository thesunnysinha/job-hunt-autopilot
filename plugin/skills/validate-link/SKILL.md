---
name: validate-link
description: Decides whether a redirect from a job posting to another site is genuine or a scam, using public facts and the link gate. Use when an apply flow leaves LinkedIn or a job board, when a queued link points to an unknown site, or when the user asks "is this link safe".
---

# Validate a job link

A company site or a real third-party recruiter is fine. A scam site is not. Never enter anything on a page until this passes.

## 1. Collect (read only)

1. Redirect chain: the urls from the job posting to the final page (note every hop).
2. Company's real domain: search the company name; use its own site and its LinkedIn page. Do not take the domain from the posting itself.
3. Domain age: fetch `https://rdap.org/domain/<registrable domain>` and read the registration event date. If unavailable, leave it unknown.
4. What the page asks for: a fee or deposit, Aadhaar, PAN, passport or bank details before any interview, a move to WhatsApp or Telegram, a recruiter on a free mail address while claiming to be the company.
5. If the site is not the company and not a known ATS: is it a recruiter or staffing firm? Look for a registered business, its own site with an address and phone, a matching LinkedIn company page with real employees, and the same job on the company's own careers page. Write the proof in one sentence. No proof means not verified.

Use WebSearch and WebFetch only. Do not open the page in the signed-in browser.

## 2. Gate

`echo '{...}' | python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_gates.py link` with `url`, `hops`, `company`, `company_domain`, `recruiter_verified`, `recruiter_evidence`, `domain_age_days`, `asks_payment`, `asks_sensitive_id_early`, `contact_via_messenger`, `free_email_contact`. The flags carry `verdict:<name>`. Allow only for `genuine` and `third_party`.

## 3. Record and act

- Write on `applications/{id}`: `linkVerdict`, `linkReasons` (list), `linkChecked` (ISO time). The panel shows it in the application detail.
- `genuine` or `third_party`: continue. When an account is needed pass the host as `validated_hosts` to the `account` gate.
- `suspicious` or `unknown`: do not proceed. Set `status: "skipped"` with `reason: "Link not verified: <first reason>"` and `blockedUrl` so the user can look; they can reply from the panel.
- `scam`: set `skipped`, reason "Looks like a scam: <reason>", and add one dated lesson to memory (domain only, no personal data). Never open it again.

Say plainly in the report which links were checked and what each verdict was. Never call a link genuine from the look of the page alone.
