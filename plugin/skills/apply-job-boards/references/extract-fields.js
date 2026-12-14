// List the visible fields of an application form, as data for jobhunt_answers.py match.
// Paste the whole function into the browser tool's evaluate or javascript step and use its return value.
// Reads the page and adds one data-jha-field attribute per field so the field can be found again; it types nothing.
// Adapted from JobApplyAgent's extract-form-fields (Levon Zhao, MIT; see THIRD_PARTY_NOTICES.md).
// Record: {index, label, type, required, options, currentValue, placeholder, selector, accept?, never_fill?}
// type: text|email|tel|url|number|date|textarea|select|combobox|radio|checkbox|file|password
() => {
  const fields = [];
  const seenGroups = new Set();
  const clean = (s) => String(s || '').replace(/ /g, ' ').replace(/\s+/g, ' ')
    .replace(/\s*\*+\s*$/, '').replace(/\s*\(required\)\s*$/i, '').trim();
  const visible = (el) => {
    if (!el || !el.getBoundingClientRect) return false;
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      const cs = getComputedStyle(n);
      if (cs.display === 'none' || cs.visibility === 'hidden' || cs.opacity === '0') return false;
      if (n.hidden || n.getAttribute('aria-hidden') === 'true') return false;
    }
    const r = el.getBoundingClientRect();
    return r.width > 0 || r.height > 0 || el.type === 'file';
  };
  const textOf = (n) => {
    const c = n.cloneNode(true);
    c.querySelectorAll('input, textarea, select, button, script, style').forEach((x) => x.remove());
    return clean(c.innerText || c.textContent);
  };
  const labelFor = (el) => {
    if (el.id) {
      const l = document.querySelector('label[for="' + CSS.escape(el.id) + '"]');
      if (l) { const t = textOf(l); if (t) return t; }
    }
    const wrap = el.closest('label');
    if (wrap) { const t = textOf(wrap); if (t) return t; }
    const by = el.getAttribute('aria-labelledby');
    if (by) {
      const t = clean(by.split(/\s+/).map((i) => { const e = document.getElementById(i); return e ? e.textContent : ''; }).join(' '));
      if (t) return t;
    }
    if (el.getAttribute('aria-label')) return clean(el.getAttribute('aria-label'));
    let p = el.parentElement;
    for (let i = 0; i < 6 && p; i++, p = p.parentElement) {
      const c = p.querySelector(':scope > label, :scope > legend, :scope > [class*="label" i], :scope > [class*="question" i]');
      if (c && !c.contains(el)) { const t = textOf(c); if (t && t.length < 300) return t; }
    }
    let w = el;
    for (let i = 0; i < 4 && w; i++, w = w.parentElement) {
      for (let s = w.previousElementSibling; s; s = s.previousElementSibling) {
        if (/^(INPUT|TEXTAREA|SELECT|BUTTON)$/.test(s.tagName)) break;
        const t = textOf(s);
        if (t && t.length >= 2 && t.length < 300) return t;
      }
    }
    return clean(el.placeholder || el.name || '');
  };
  const mark = (el) => {
    if (!el.getAttribute('data-jha-field')) el.setAttribute('data-jha-field', String(fields.length));
    return '[data-jha-field="' + el.getAttribute('data-jha-field') + '"]';
  };
  const listboxOptions = (el) => {
    const id = el.getAttribute('aria-controls') || el.getAttribute('aria-owns');
    const box = id && document.getElementById(id);
    return box ? Array.from(box.querySelectorAll('[role="option"]')).map((o) => clean(o.textContent)).filter(Boolean) : [];
  };
  document.querySelectorAll('input, textarea, select, [role="combobox"], [contenteditable="true"]').forEach((el) => {
    if (!visible(el) || el.disabled) return;
    const tag = el.tagName;
    let type = tag === 'INPUT' ? (el.type || 'text').toLowerCase() : tag === 'TEXTAREA' ? 'textarea' : tag === 'SELECT' ? 'select' : 'combobox';
    if (el.getAttribute('contenteditable') === 'true') type = 'textarea';
    if (['hidden', 'submit', 'button', 'reset', 'image', 'search'].includes(type)) return;
    if (tag === 'INPUT' && el.getAttribute('role') === 'combobox') type = 'combobox';
    let label = labelFor(el);
    let options = [];
    let currentValue = '';
    const required = !!el.required || el.getAttribute('aria-required') === 'true' ||
      /\*\s*$/.test((el.closest('label') || {}).textContent || '');
    if (type === 'radio' || (type === 'checkbox' && el.name && document.querySelectorAll('input[type="checkbox"][name="' + CSS.escape(el.name) + '"]').length > 1)) {
      const key = type + ':' + (el.name || label);
      if (seenGroups.has(key)) return;
      seenGroups.add(key);
      const group = el.name ? Array.from(document.querySelectorAll('input[type="' + type + '"][name="' + CSS.escape(el.name) + '"]')).filter(visible) : [el];
      options = group.map((r) => labelFor(r) || r.value).filter(Boolean);
      currentValue = group.filter((r) => r.checked).map((r) => labelFor(r) || r.value).join(', ');
      const fs = el.closest('fieldset');
      const legend = fs && fs.querySelector('legend');
      const holder = el.closest('[role="radiogroup"], [role="group"]');
      label = (legend && textOf(legend)) || (holder && holder.getAttribute('aria-label')) ||
        (holder && holder.getAttribute('aria-labelledby') && clean((document.getElementById(holder.getAttribute('aria-labelledby')) || {}).textContent)) ||
        (fs && textOf(fs).slice(0, 300)) || label;
      if (type === 'checkbox') type = 'checkbox_group';
    } else if (type === 'select') {
      options = Array.from(el.options).map((o) => clean(o.text)).filter((t) => t && !/^(--|select|please select|choose)/i.test(t));
      const o = el.options[el.selectedIndex];
      currentValue = o && el.selectedIndex > 0 ? clean(o.text) : '';
    } else if (type === 'combobox') {
      options = listboxOptions(el);
      currentValue = clean(el.value || el.textContent);
    } else if (type === 'checkbox') {
      currentValue = el.checked ? 'true' : '';
    } else if (type !== 'file' && type !== 'password') {
      currentValue = el.value != null ? String(el.value) : clean(el.textContent);
    }
    const rec = { index: fields.length, label, type, required, options, currentValue, placeholder: el.placeholder || '', selector: mark(el) };
    if (type === 'file') rec.accept = el.accept || '';
    if (type === 'password' || /otp|one[- ]time|captcha|verification code/i.test(label + ' ' + (el.name || '') + ' ' + (el.autocomplete || ''))) {
      rec.never_fill = true;
      rec.currentValue = '';
    }
    fields.push(rec);
  });
  return fields;
}
