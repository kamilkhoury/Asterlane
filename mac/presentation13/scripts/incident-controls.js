function action85(op, label, args = '') {
  return '<button type="button" data-do="' + op + '" ' + args + '>' + esc(label) + '</button>'
}
function description85(c) {
  const x = c.x,
    k = type85(x),
    p = proof85(x),
    active = prior84.has(x.key),
    fresh = current85(),
    j = job85(x),
    rule = kinds85[k] || ['signalsBody', 'Impact is unknown.', 'Check the original source']
  const checkable =
    Object.hasOwn(kinds85, k) &&
    (k !== 'integrity' || (!!catalog85() && !s.portable && !!window.webkit?.messageHandlers?.pulse))
  const age = Math.max(0, Math.floor(s.ts - c.at))
  const duration = Math.floor(age / 3600) + 'h ' + Math.floor((age % 3600) / 60) + 'm ' + (age % 60) + 's'
  const next = !fresh
    ? 'Waiting for live telemetry'
    : k === 'integrity'
      ? 'Next completed catalog cycle · ' + (catalog85()?.status || 'Waiting for catalog evidence')
      : checkable
        ? 'Next fresh source reading'
        : 'Inspect the original source'
  const state = s.board121?.active?.[x.key]?.state
  const holdActions = state === 'recovering' || state === 'unknown'
  const status = holdActions ? noticeLabel109(x) : !fresh
    ? 'Stale data · verification paused' +
      (c.outcome85?.startsWith('Check timed out') ? ' · Check timed out' : '')
    : c.check85
      ? 'Checking · ' + c.check85.n + ' of 2'
      : c.verified
        ? '✓ Verified · ' + stamp(c.verified)
        : active
          ? k === 'runtime'
            ? 'Inference watch'
            : c.request
              ? 'Still active · monitoring'
              : 'Active'
          : c.n
            ? 'Checking · 1 of 2 readings'
            : 'No longer reported · unverified'
  const pending = c.pending85 || c.check85
  const verify =
    !c.verified && fresh && checkable && !holdActions
      ? action85(
          'verify',
          c.pending85 ? 'Request sent' : c.check85 ? 'Checking…' : 'Verify again',
          pending ? 'aria-disabled="true"' : '',
        )
      : ''
  const feedback = c.outcome85 || c.request
  let buttons = '',
    observed = ''
  if (active && fresh && !s.portable && !holdActions) {
    if (['cpu', 'memory', 'power', 'thermal', 'battery', 'runtime'].includes(k)) {
      const top = activity61(k === 'memory' ? 5 : ['power', 'battery'].includes(k) ? 3 : 0)
        .filter((v) => v.pid > 1 && s.control.ids?.[v.pid])
        .slice(0, 3)
      if (top.length) {
        observed =
          '<div class="contrib85"><small>Current contributors · attribution is not proof of cause</small>' +
          top
            .map(
              (v) =>
                '<div><span>' +
                esc(v.name) +
                ' · ' +
                esc(v.text) +
                '</span>' +
                action85(
                  'process',
                  'Controls',
                  'data-pid="' + Number(v.pid) + '" data-birth="' + esc(s.control.ids[v.pid]) + '"',
                ) +
                '</div>',
            )
            .join('') +
          '</div>'
      }
      if (s.mode === 'Observe') buttons += action85('adaptive', 'Use adaptive queue')
      for (const q of s.queue || [])
        if (
          ['Inventory', 'SHA-256', 'Duplicates'].includes(q.kind) &&
          ['Running', 'Paused'].includes(q.state)
        )
          buttons += action85(
            q.state === 'Paused' ? 'continue' : 'pause',
            (q.state === 'Paused' ? 'Resume ' : 'Pause ') + q.name,
            'data-id="' + esc(q.id) + '" data-revision="' + esc(q.revision126 || '') + '"',
          )
    }
    if (k === 'disk') buttons += action85('folder', 'Scan a folder')
    if (
      k === 'queue' &&
      j?.state === 'Error' &&
      ['SHA-256', 'Inventory', 'Duplicates'].includes(j.kind) &&
      /^[0-9a-f]{16}$/.test(j.id)
    )
      buttons += action85('retry', 'Retry read-only check')
  }
  const line = (label, txt) =>
    '<div class="fact85"><small>' + label + '</small><div>' + esc(txt) + '</div></div>'
  return (
    '<div class="detail85">' +
    line(
      'First seen · this session',
      new Date(c.at * 1000).toLocaleString() + ' · ' + duration + ' elapsed',
    ) +
    line('Observed trigger', x.why) +
    line('Possible downstream effect', rule[1]) +
    line('Next step', x.action) +
    observed +
    '<div class="tools85">' +
    buttons +
    action85('locate', 'Show affected area ↗') +
    '</div><div class="proof85 ' +
    (c.verified ? 'ok85' : '') +
    '"><div class="spread"><div role="status" aria-atomic="true"><b>' +
    esc(status) +
    '</b>' +
    (feedback ? '<p>' + esc(feedback) + '</p>' : '') +
    '</div>' +
    verify +
    '</div><p>' +
    'Resolution · ' +
    esc(rule[2]) +
    (k !== 'integrity' && checkable ? ' · two fresh readings' : '') +
    '</p><p>Next check · ' +
    esc(next) +
    '</p><small>' +
    esc(c.start) +
    ' → ' +
    esc(c.verified ? c.reading : p.reading) +
    '</small>' +
    (k === 'runtime'
      ? '<p>A quiet server can still accept requests. This check leaves it running. The watch clears when activity resumes or the server stops.</p>'
      : '') +
    '</div></div>'
  )
}
function renderIssues85(el, list, scope) {
  if (el.matches(':active')) return
  el.dataset.scope = scope
  const key = selected85.get(scope),
    c = cases85.get(key)
  const rows = list.slice()
  if (c && !c.verified && Object.hasOwn(kinds85, type85(c.x)) && !rows.some((v) => v.key === key))
    rows.unshift({
      ...c.x,
      level: '',
      title:
        key === 'integrity' ? 'Integrity · awaiting confirmation' : 'Awaiting confirmation · ' + c.x.title,
    })
  el.hidden = !rows.length
  const prev = document.activeElement,
    inside = el.contains(prev),
    focus = inside
      ? [prev.closest('article')?.dataset.id, prev.dataset.do, prev.dataset.pid, prev.dataset.id]
      : null
  const html =
    (scope !== 'inbox' && rows.length
      ? '<div class="spread head85"><b>' +
        esc(scope === 'signals' ? 'All issues' : scope === 'downloads' ? 'Alerts' : titles[scope]) +
        '　·　' +
        list.length +
        ' active</b><small>Choose an issue to inspect</small></div>'
      : '') +
    rows
      .map((x) => {
        const expanded = x.key === key && c
        return (
          '<article class="' +
          x.level +
          (needsAttention(x) ? '" data-urgent data-id="' : '" data-id="') +
          esc(x.key) +
          '"><button class="notice85" data-key="' +
          esc(x.key) +
          '" aria-expanded="' +
          !!expanded +
          '">' +
          (prior84.has(x.key) && ['red','amber','blue','gray'].includes(x.level)
            ? '<span class="tag ' + x.level + '">' + esc(noticeLabel109(x)) + '</span>'
            : '<small>Review</small>') +
          '<strong>' +
          esc(x.title) +
          '</strong><small>' +
          esc(stamp(x.key === 'integrity' ? s.board121?.active?.integrity?.start ?? x.at : x.at)) +
          '</small><span>' +
          (expanded ? '−' : '+') +
          '</span></button>' +
          (x.key === 'integrity' ? integrityStatus() : '') +
          (expanded ? description85(c) : '') +
          '</article>'
        )
      })
      .join('')
  if (el.dataset.render === html) return
  const scroll = el.scrollTop
  updateLiveRegion(el, html)
  el.scrollTop = scroll
  if (focus && !prev.isConnected)
    (
      Array.from(el.querySelectorAll('button')).find(
        (b) =>
          b.closest('article')?.dataset.id === focus[0] &&
          b.dataset.do === focus[1] &&
          b.dataset.pid === focus[2] &&
          b.dataset.id === focus[3],
      ) ||
      el.querySelector('button') ||
      (scope === 'inbox' ? $('inbox84').querySelector('button') : $('nav' + scope))
    )?.focus({ preventScroll: true })
}
function focusArea85(x, scroll) {
  const k = type85(x)
  const id = (kinds85[k] || ['signalsBody'])[0]
  const target =
    k === 'queue' ? [...$('queueBody').children].find((el) => el.dataset.job85 === x.key.slice(6)) : $(id)
  if (!target || !target.getClientRects().length) return
  target.classList.add('spot85')
  if (scroll) target.scrollIntoView({ block: 'center' })
}
function click85(e) {
  const b = e.target.closest('button'),
    article = b?.closest('article')
  if (!article || b.closest('.meterInspect')) return
  const key = article.dataset.id,
    c = cases85.get(key),
    scope = e.currentTarget.dataset.scope
  if (!c) return
  const x = c.x,
    op = b.dataset.do
  if (!op) {
    if (selected85.get(scope) === key) selected85.delete(scope)
    else selected85.set(scope, key)
  } else if (op === 'reviewIntegrity' && key === 'integrity') {
    if (!current85() || !s.sentinel86?.issues || s.portable) return
    if ($('inbox84').open) $('inbox84').close()
    go('downloads', 'integrity')
    if (!$('desk105').open) open105()
    else $('desk105').scrollIntoView({ block: 'start' })
    $('desk105').querySelector('summary')?.focus({ preventScroll: true })
    return
  } else if (op === 'locate') {
    if ($('inbox84').open) $('inbox84').close()
    selected85.set(x.page, key)
    jump85 = x
    if (x.page === 'queue') {
      $('state42').value = 'All'
      $('qfind').value = ''
    }
    if (x.page === 'system') {
      $('hw42').selectedIndex = 0
      if (x.key === 'thermal') view80 = 6
    }
    if (x.page === 'jobs') {
      $('search').value = ''
      $('load42').selectedIndex = 0
    }
    document.querySelectorAll('.spot85').forEach((n) => n.classList.remove('spot85'))
    go(x.page, key)
    focusArea85(x, true)
    setTimeout(() => {
      if (jump85 === x) {
        jump85 = null
        document.querySelectorAll('.spot85').forEach((n) => n.classList.remove('spot85'))
      }
    }, 7000)
    return
  } else if (!current85()) return
  else if (op === 'verify') {
    if (c.verified || c.pending85 || c.check85 || !Object.hasOwn(kinds85, type85(x))) return
    if (key === 'integrity') {
      const r = catalog85()
      if (!r || s.portable || !window.webkit?.messageHandlers?.pulse) return
      try {
        send('verifyNotice86')
      } catch {
        c.request = 'Catalog recheck unavailable.'
        tick85()
        if ($('inbox84').open) drawInbox84()
        return
      }
      c.pending85 = { id: r.requested, ts: s.ts, wall: Date.now() }
      c.request = 'Catalog recheck requested. Waiting for acknowledgment.'
    } else beginCheck85(c)
    c.n = 0
    c.checked = proof85(x).at
    c.floor = c.checked
  } else if (prior84.has(key) && !s.portable) {
    if (op === 'process') {
      const pid = Number(b.dataset.pid)
      if (pid > 1 && s.control.ids[pid] && String(s.control.ids[pid]) === b.dataset.birth) {
        panel46([pid])
        return
      }
    }
    if (op === 'folder' && x.key === 'disk') send('folder')
    else if (op === 'adaptive' && s.mode === 'Observe') send('mode', 'Adaptive')
    else if (op === 'retry' && job85(x)?.state === 'Error' && /^[0-9a-f]{16}$/.test(x.key.slice(6)))
      send('recheck85', x.key.slice(6))
    else if (['pause', 'continue'].includes(op)) {
      const q = s.queue.find((z) => z.id === b.dataset.id)
      if (
        !q ||
        !['SHA-256', 'Inventory', 'Duplicates'].includes(q.kind) ||
        q.state !== (op === 'pause' ? 'Running' : 'Paused')
      )
        return
      if (!queueAction(op, q.id, b.dataset.revision, op === 'pause' ? 'Paused' : 'Queued')) return
    } else return
    c.outcome85 = null
    c.request = 'Action requested at ' + stamp(s.ts) + '. Awaiting independent readings.'
  }
  tick85()
  if ($('inbox84').open) drawInbox84()
}
$('items84').addEventListener('click', click85)
