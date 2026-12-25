'use strict'
const $ = (id) => document.getElementById(id)
const all = (q, root = document) => Array.from(root.querySelectorAll(q))
const E = (x) =>
    String(x ?? '')
        .replaceAll('&', '&amp;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;')
        .replaceAll('"', '&quot;')
const paths = {
    book: 'M12 6Q7 3 2 5v15q5-2 10 1 5-3 10-1V5q-5-2-10 1v15',
    down: 'm6 9 6 6 6-6',
    folder: 'M3 18V5q0-1 1-1h5l3 3h8v4M4 20h15l3-9H6l-3 8Z',
    download: 'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
    play: 'M6 4 20 12 6 20Z',
    build: 'm12 3 10 5-10 5L2 8Zm-10 9 10 5 10-5M2 16l10 5 10-5',
    code: 'M7 7l-5 5 5 5m10-10 5 5-5 5M14 3l-4 18',
    file: 'M5 2h9l5 5v15H5ZM14 2v6h5m-10 5h6m-6 4h5',
    more: 'M4 12h1m6 0h1m6 0h1',
    terminal: 'm4 6 6 6-6 6m9 0h7',
    copy: 'M9 8h12v13H9ZM5 16H3V3h12v2',
    tree: 'M9 2h6v5H9Zm3 5v5m-8 4v-4h16v4M1 16h6v5H1Zm16 0h6v5h-6Z',
    tokens: 'M3 5h3v3H3Zm7 1h11M3 11h3v3H3Zm7 1h11M3 17h3v3H3Zm7 1h11',
    steps: 'M4 2v12q0 4 4 4h11m-4-4 4 4-4 4M4 8h15m-4-4 4 4-4 4',
    layers: 'M3 5h18M3 10h9M3 15h18M3 20h12',
    table: 'M3 3h18v18H3Zm0 6h18M3 15h18M9 9v12m6-12v12',
    expand: 'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
    shrink: 'M9 3v6H3m18 0h-6V3m0 18v-6h6M3 15h6v6',
    fit: 'M3 8V3h5m8 0h5v5m0 8v5h-5m-8 0H3v-5M8 8h8v8H8Z',
    plus: 'M12 4v16M4 12h16',
    minus: 'M4 12h16',
    reset: 'M3 4v6h6M3 10a9 9 0 1 1 1 7',
    ok: 'M22 12A10 10 0 1 1 2 12a10 10 0 1 1 20 0M7 12l3.5 3.5 6-7',
    bad: 'M22 12A10 10 0 1 1 2 12a10 10 0 1 1 20 0M12 6v7m0 4v.1',
    prev: 'm15 6-6 6 6 6',
    next: 'm9 6 6 6-6 6',
    pause: 'M8 5v14M16 5v14',
}
const icon = (k) =>
    `<svg width="17" height="17" viewBox="0 0 24 24" fill="${k === 'play' ? 'currentColor' : 'none'}" stroke="currentColor" stroke-width="${k === 'more' ? 3 : 1.8}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[k]}"/></svg>`
all('[data-i]').forEach((i) => (i.innerHTML = icon(i.dataset.i)))
const ed = $('editor'),
    right = $('right')
const starter = 'int a = 3;\nint b = 4;\n\nint c = a * a + b * b;\nwrite(c);\n'
const stageNames = {
    lex: '词法错误',
    parse: '语法错误',
    lexer_gen: '词法规则错误',
    parser_gen: '文法错误',
    load: '分析表错误',
    engine: '编译中断',
    ast: 'AST 错误',
    ir: '中间代码错误',
    render: '绘图错误',
    io: '读写错误',
}
let texts = [starter, '', ''],
    original = [],
    examples = [],
    filename = 'main.mc',
    file = 0,
    result = {},
    view = 'tree',
    treeMode = 'AST',
    tableMode = 'dfa',
    irMode = 'quad',
    trace = [],
    step = 0,
    mark = null,
    dirty = true,
    busy = false,
    dispose = null,
    timer = null,
    logText = '',
    notice
const positions = [0, 0, 0]
const baseline = [starter, '', '']
function toast(msg) {
    clearTimeout(notice)
    $('toast').hidden = false
    $('toast').textContent = msg
    notice = setTimeout(() => ($('toast').hidden = true), 2400)
}
function color(s, which = 0) {
    if (which === 1 || which === 2)
        return s
            .split('\n')
            .map((line) => {
                if (line.trim().startsWith('#'))
                    return '<span class="comment">' + E(line) + '</span>'
                return E(line).replace(
                    /^(\(\d+\)|@\w+|\S+)(\s+)(keep|skip)?/,
                    (m, a, b, c) =>
                        `<span class="symbol">${a}</span>${b}<span class="kw">${c || ''}</span>`,
                )
            })
            .join('\n')
    return s.replace(/%t\d+|@L\d+|[A-Za-z_]\w*|\d+|[^\w]/g, (t) => {
        let cl = /^(int|if|else|while|ifFalse|goto)$/.test(t)
            ? 'kw'
            : /^(write|read)$/.test(t)
              ? 'fn'
              : /^\d/.test(t)
                ? 'number'
                : /^[%@]/.test(t)
                  ? 'temp'
                  : ''
        return cl ? `<span class="${cl}">${t}</span>` : E(t)
    })
}
function sync() {
    $('paint').scrollTop = ed.scrollTop
    $('paint').scrollLeft = ed.scrollLeft
    $('numbers').style.top = -ed.scrollTop + 'px'
}
function cursor() {
    const left = ed.value.slice(0, ed.selectionStart),
        line = left.split('\n').length
    $('pos').textContent = `行 ${line}，列 ${left.length - left.lastIndexOf('\n')}`
    $('numbers').querySelector('.current')?.classList.remove('current')
    $('numbers').children[line - 1]?.classList.add('current')
}
function flags() {
    all('[data-f]').forEach((b, i) => b.classList.toggle('changed', texts[i] !== baseline[i]))
}
function paint() {
    flags()
    const value = ed.value,
        m = mark?.file === file ? mark : null
    let html = color(value, file)
    if (m?.ruleAction) {
        // Deleted lines stay empty in the editor. Show the original only in the paint layer.
        const label = m.removed || value.slice(m.start, m.end)
        const highlight = text => '<mark class="rule-' + m.ruleAction + '">' + E(text) + '</mark>'
        html = color(value.slice(0, m.start), file) + highlight(label)
        const offset = m.second ? value.indexOf(m.second, m.end) : -1
        if (offset >= 0) {
            html += color(value.slice(m.end, offset), file) + highlight(m.second)
                + color(value.slice(offset + m.second.length), file)
        } else html += color(value.slice(m.end), file)
    } else if (m)
        html =
            color(value.slice(0, m.start), file) +
            `<mark class="${m.bad ? 'bad' : ''}">${E(value.slice(m.start, m.end)) || ' '}</mark>` +
            color(value.slice(m.end), file)
    $('paint').innerHTML = html + '\n'
    $('numbers').innerHTML = value
        .split('\n')
        .map((_, i) => `<div class="${m?.bad && m.line === i + 1 ? 'bad' : ''}">${i + 1}</div>`)
        .join('')
    cursor()
    sync()
}
function switchFile(i) {
    positions[file] = ed.scrollTop
    file = i
    ed.value = texts[i]
    ed.setSelectionRange(0, 0)
    $('filename').textContent = filename
    $('lang').textContent = ['mini-C', 'LEX', 'CFG'][i]
    all('[data-f]').forEach((b) => b.classList.toggle('active', Number(b.dataset.f) === i))
    paint()
    ed.scrollTop = positions[i]
    ed.scrollLeft = 0
    sync()
}
function locate(t, f = 0, bad = false, ruleHighlight = {}) {
    if (!t?.line) {
        mark = null
        paint()
        return
    }
    if (file !== f) switchFile(f)
    const lines = texts[f].split('\n')
    const start =
        lines.slice(0, t.line - 1).reduce((n, x) => n + x.length + 1, 0) + (t.column || 1) - 1
    const len = t.lexeme?.length ?? (t.column ? 1 : lines[t.line - 1]?.length || 0)
    mark = { file: f, start, end: start + len, line: t.line, bad, ...ruleHighlight }
    ed.setSelectionRange(start, start)
    paint()
    const yy = (t.line - 1) * parseFloat(getComputedStyle(ed).lineHeight)
    if (yy < ed.scrollTop || yy + 65 > ed.scrollTop + ed.clientHeight)
        ed.scrollTop = Math.max(0, yy - ed.clientHeight * 0.42)
    const xx = (t.column - 1) * parseFloat(getComputedStyle(ed).fontSize) * 0.55
    if (xx < ed.scrollLeft || xx + 110 > ed.scrollLeft + ed.clientWidth)
        ed.scrollLeft = Math.max(0, xx - ed.clientWidth * 0.45)
    sync()
}
const focusToken = (i) => locate(result.tokens?.[i])
function status(kind, s, stats = '') {
    $('status').className = kind
    $('status').innerHTML = (kind ? icon(kind) : '') + E(s)
    $('stats').textContent = stats
}
function output(title, s, error = false) {
    $('log').scrollTop = 0
    logText = s
    $('consoleTitle').textContent = title
    $('copy').disabled = !s
    $('log').innerHTML =
        title === '三地址码' && s
            ? s
                  .trimEnd()
                  .split('\n')
                  .map((l, i) => `<div class="line"><span>${i + 1}</span>${color(l)}</div>`)
                  .join('')
            : `<p class="${error ? 'error' : 'muted'}">${E(s || '无指令')}</p>`
}
function invalidate() {
    if (!dirty) {
        dirty = true
        result = {}
        mark = null
        trace = []
        draw()
        output('编译输出', '等待编译')
    }
    status('', '已修改，等待编译')
}
ed.oninput = () => {
    texts[file] = ed.value
    if (mark?.ruleAction) mark = null
    if (session) {
        session.pair = null
        $('ruleDiff').hidden = true
        $('expNote').textContent = '内容已编辑，请手动编译。'
    }
    invalidate()
    paint()
}
ed.onscroll = sync
ed.onselect = ed.onkeyup = ed.onclick = cursor
ed.onkeydown = (e) => {
    if (e.key === 'Tab' && !e.shiftKey) {
        e.preventDefault()
        document.execCommand('insertText', false, '    ')
    }
}
all('[data-f]').forEach((b) => (b.onclick = () => switchFile(+b.dataset.f)))
function parseTrace() {
    const t = result.tokens,
        table = result.slr
    if (!t || !table) return []
    const stack = [table.start],
        symbols = [],
        steps = []
    let i = 0
    while (i < t.length && steps.length < 20000) {
        const state = stack.at(-1),
            a = table.action[state]?.[t[i].kind] || 'error'
        const row = {
            state,
            i,
            a,
            states: stack.slice(-36).join(' '),
            sym: symbols.slice(-25).join(' '),
            depth: stack.length,
        }
        steps.push(row)
        if (a === 'acc' || a === 'error') return steps
        if (a.startsWith('s')) {
            stack.push(+a.slice(1))
            symbols.push(t[i++].kind)
        } else {
            const rule = table.rules[a.slice(1)],
                n = rule.rhs.length
            stack.length -= n
            symbols.length -= n
            const dest = table.goto[stack.at(-1)][rule.lhs]
            row.rule = rule.lhs + ' → ' + (rule.rhs.join(' ') || 'ε')
            row.go = `GOTO[${stack.at(-1)}, ${rule.lhs}] = ${dest}`
            stack.push(dest)
            symbols.push(rule.lhs)
        }
    }
    return steps
}
async function execute(only = false) {
    if (busy || !original.length) return
    if (only && session?.test.scan) return toast('独立词法实验请点「编译」进行扫描')
    busy = true
    stop()
    mark = null
    paint()
    labControls(true)
    $('run').disabled = $('build').disabled = true
    ed.readOnly = true
    status('', only ? '正在生成分析表…' : '编译中…')
    const t = performance.now()
    try {
        const resp = await fetch(session?.test.scan ? '/scan' : only ? '/generate' : session?.test.compare ? '/compare' : '/compile', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(texts),
        })
        result = await resp.json()
        if (session && !only && !session.test.compare && result.error?.stage !== 'engine') {
            if (session.modified && texts.every((text, i) => text === baseline[i])) {
                session.pair = null
                try {
                    const before = await referenceResult(session.test)
                    session.pair = {before, after: result}
                } catch {
                    // Keep the user's compile result even when the reference request fails.
                }
            } else if (session.pair) session.pair.before = result
        }
    } catch {
        result = { error: { stage: 'engine', message: '本地服务未连接，请重新启动工作台。' } }
    }
    busy = false
    labControls(false)
    ed.readOnly = false
    $('run').disabled = $('build').disabled = false
    dirty = false
    trace = parseTrace()
    step = 0
    const err = result.error
    const ms = Math.round(performance.now() - t) + ' ms'
    const stats = result.dfa
        ? `DFA ${Object.keys(result.dfa.edges).length} 状态　 SLR(1) ${result.meta.items.length} 状态　 ${ms}`
        : ms
    if (err) {
        const name = stageNames[err.stage] || err.stage,
            at = err.line ? ` · ${err.line} 行 ${err.column || 1} 列` : ''
        status('bad', name + at, stats)
        output(name + at, err.message, true)
        $('console').classList.remove('closed')
        const idx = err.stage === 'lexer_gen' ? 1 : err.stage === 'parser_gen' ? 2 : 0
        if (err.stage !== 'load' && err.stage !== 'engine' && idx !== file) switchFile(idx)
        locate(err, idx, true)
        if (err.stage === 'parse' && trace.length) {
            view = 'parse'
            step = Math.max(0, trace.length - 1)
        } else if (!result.ast) view = 'tree'
    } else if (session?.test.scan) {
        status('ok', '词法扫描成功', ms)
        output('独立词法实验', result.tokens.map(t => t.lexeme + ' → ' + t.kind).join('\n'))
        view = 'tokens'
        switchFile(0)
    } else if (only) {
        status('ok', '分析表已生成', stats)
        view = 'tables'
        tableMode = file === 2 ? 'states' : 'dfa'
        output(
            '生成结果',
            `DFA　${Object.keys(result.dfa.edges).length} 个状态\nSLR(1)　${result.meta.items.length} 个状态，${Object.keys(result.slr.rules).length} 条产生式\n冲突处理　${result.slr.resolutions.length} 处`,
        )
    } else {
        status(
            'ok',
            '编译成功',
            `${result.tokens.length} 个 Token（含 EOF）　 ${result.ir.length} 条指令　 ${ms}`,
        )
        output('三地址码', result.text)
        if (view === 'tables') view = 'tree'
        if (file !== 0) switchFile(0)
    }
    if (session && !only && !err && !session.test.scan) view = 'tree'
    if (result.comparison && result.dfa) {
        view = 'tables'
        tableMode = 'compare'
    }
    if (session && !only && result.slr) {
        const test = session.test
        if (test === syntax[0] || test === syntax[1] || test === conflict) {
            tableMode = test === syntax[0] ? 'sets' : 'conflict'
            view = 'tables'
        } else if (test === keyword && result.tokens) view = 'tokens'
        else if (test === subtraction && !err) view = 'ir'
    }
    draw()
    if (session) showExperimentResult(only)
}
$('build').onclick = () => execute(true)
$('run').onclick = () => execute()
$('fold').onclick = () => $('console').classList.toggle('closed')
$('copy').onclick = async () => {
    try {
        await navigator.clipboard.writeText(logText)
        toast('已复制')
    } catch {
        toast('请选择文本后复制')
    }
}
function expand() {
    const large = document.body.classList.toggle('large')
    $('expand').innerHTML = icon(large ? 'shrink' : 'expand')
}
$('expand').onclick = expand
all('[data-view]').forEach(
    (b) =>
        (b.onclick = () => {
            view = b.dataset.view
            draw()
        }),
)
function table(head, rows, select = false) {
    return (
        '<div class="scroll"><table><thead><tr>' +
        head.map((h) => '<th>' + E(h) + '</th>').join('') +
        '</tr></thead><tbody>' +
        rows
            .map(
                (r, i) =>
                    `<tr ${select ? 'class="pick" data-row="' + i + '"' : ''}>` +
                    r.map((c) => '<td>' + E(c ?? '—') + '</td>').join('') +
                    '</tr>',
            )
            .join('') +
        '</tbody></table></div>'
    )
}
function group(list, current) {
    return (
        '<div class="group">' +
        list
            .map(
                ([id, l]) =>
                    `<button class="${current === id ? 'active' : ''}" data-mode="${id}">${E(l)}</button>`,
            )
            .join('') +
        '</div>'
    )
}
function draw() {
    if (!result.error && mark && (view === 'tree' || view === 'tables' || view === 'ir'))
        focusToken(null)
    stop()
    dispose?.()
    dispose = null
    all('[data-view]').forEach((b) => b.classList.toggle('active', b.dataset.view === view))
    const data = {
        tree: treeMode === 'AST' ? result.ast : result.cst,
        tokens: result.dfa || result.tokens,
        parse: trace.length,
        ir: result.ir,
        tables: result.dfa,
    }
    if (!data[view]) {
        const err = result.error
        if (view === 'tree' && result.cst && treeMode === 'AST') treeMode = 'CST'
        else {
            right.innerHTML = `<div class="empty"><h3>${E(err ? stageNames[err.stage] : '等待编译')}</h3><p>${E(err?.message || (result.dfa ? '分析表已生成，编译源程序后可查看结果。' : '编辑完成后按 Ctrl + Enter 编译。'))}</p><button id="retry">${icon('play')} 编译</button></div>`
            $('retry').onclick = () => execute()
            return
        }
    }
    if (view === 'tree') showTree()
    if (view === 'tokens') lexical()
    if (view === 'parse') showParse()
    if (view === 'ir') showIR()
    if (view === 'tables') showTables()
}
function showTree() {
    const cst = treeMode === 'CST'
    const legend = cst
        ? [
              ['非终结符', '#ffffff', '#b7c4ce'],
              ['终结符', '#d8f3e7', '#71b69a'],
          ]
        : [
              ['语句', '#d5e6ff', '#93b5e9'],
              ['运算符', '#ffdbc1', '#e5a77f'],
              ['标识符', '#c9ecdf', '#7abda7'],
              ['常量', '#e4e0f1', '#bcb5d5'],
          ]
    right.innerHTML = `<div class="chart"><svg aria-label="${treeMode} 语法树"><g class="world"></g></svg>
  <div class="tools">${group(
      [
          ['AST', '抽象语法树 AST'],
          ['CST', '具体语法树 CST'],
      ],
      treeMode,
  )}<span class="ncount"></span></div>
  <div class="legend">${legend.map(([l, b, s]) => `<span style="--stroke:${s};--color:${b}">${l}</span>`).join('')}</div>
  <div class="zoom"><button data-z=".8" title="缩小">${icon('minus')}</button><button data-z="1" class="scale" title="实际大小"></button><button title="放大" data-z="1.25">${icon('plus')}</button><span class="sep"></span><button data-z="fit" title="适应画布">${icon('fit')}</button><button data-z="reset" title="展开全部并复位">${icon('reset')}</button></div></div>`
    all('[data-mode]', right).forEach((b) => {
        b.disabled = b.dataset.mode === 'AST' && !result.ast
        b.onclick = () => {
            treeMode = b.dataset.mode
            draw()
        }
    })
    dispose = treeView(cst ? result.cst : result.ast, cst, right, focusToken)
}

function showTokens() {
    const t = result.tokens
    right.innerHTML =
        `<div class="bar"><strong>Token 序列</strong><span class="muted">${t.length} 项，含 EOF</span><div class="space"></div><input id="filter" placeholder="搜索类别或词素"></div><div id="path" class="detail"></div>` +
        table(
            ['下标', '类别', '词素', '行', '列'],
            t.map((v, i) => [i, v.kind, v.lexeme || '""', v.line, v.column]),
            true,
        )
    const rows = all('tbody tr', right)
    $('filter').oninput = () =>
        rows.forEach(
            (r, i) =>
                (r.hidden = !(t[i].kind + ' ' + t[i].lexeme)
                    .toLowerCase()
                    .includes($('filter').value.toLowerCase())),
        )
    function select(i) {
        const d = result.dfa || result.scanDfa
        let state = d.start,
            desc = String(state)
        for (const c of t[i].lexeme) {
            state = d.edges[state][c]
            desc += '  ─' + c + '→  ' + state
        }
        $('path').innerHTML =
            '<small>DFA 路径</small>' +
            E(t[i].kind === 'EOF' ? '输入结束' : desc + '   ·   ' + d.accept[state])
        rows.forEach((r, j) => r.classList.toggle('sel', i === j))
        focusToken(i)
    }
    rows.forEach((r, i) => (r.onclick = () => select(i)))
    select(0)
}
function stop() {
    clearInterval(timer)
    timer = null
    if ($('auto')) $('auto').innerHTML = icon('play')
}
function showParse() {
    const cut = trace.length >= 20000 && !['acc', 'error'].includes(trace.at(-1).a)
    right.innerHTML =
        `<div class="stepbar"><button id="back" title="前一步">${icon('prev')}</button><button id="auto" title="播放或暂停">${icon('play')}</button><button id="forward" title="后一步">${icon('next')}</button><b id="progress"></b><input aria-label="分析步数" id="seek" type="range" min="0" max="${trace.length - 1}"><select aria-label="速度" id="speed"><option value="1000">1×</option><option value="500">2×</option><option value="200">5×</option><option value="100">10×</option></select></div><div class="detail" id="detail"></div>` +
        table(
            ['步', '栈顶', '向前看', '动作', '移进 / 归约'],
            trace.map((r, i) => [
                i + 1,
                r.state,
                result.tokens[r.i].kind,
                r.a,
                r.rule ||
                    (r.a === 'acc'
                        ? '接受'
                        : r.a === 'error'
                          ? '语法错误'
                          : '移进到 ' + r.a.slice(1)),
            ]),
            true,
        )
    const rows = all('tbody tr', right),
        scroll = right.querySelector('.scroll')
    function at(i, manual = true) {
        if (manual) stop()
        step = Math.max(0, Math.min(i, rows.length - 1))
        const r = trace[step],
            tok = result.tokens[r.i]
        $('seek').value = step
        $('progress').textContent = step + 1 + ' / ' + rows.length + (cut ? '+' : '')
        $('back').disabled = step === 0
        $('forward').disabled = step === rows.length - 1
        if ($('forward').disabled) stop()
        $('detail').innerHTML =
            `<div><small>状态栈</small>${r.depth > 36 ? '… ' : ''}${E(r.states)}</div><div><small>符号栈</small>${r.depth > 26 ? '… ' : ''}${E(r.sym || '∅')}</div><div><small>查表</small><b>ACTION[${r.state}, ${E(tok.kind)}] = ${r.a}</b>　${E(r.go || '')}</div>${r.a === 'error' ? '<div class="error">' + '可接受符号　' + E(result.error?.expected?.join('  ') || '∅') + '</div>' : ''}`
        scroll.querySelector('.sel')?.classList.remove('sel')
        const row = rows[step]
        row.classList.add('sel')
        scroll.scrollTop = row.offsetTop - scroll.offsetTop - scroll.clientHeight * 0.38
        locate(tok, 0, r.a === 'error')
    }
    rows.forEach((r, i) => (r.onclick = () => at(i)))
    $('seek').oninput = () => at(+$('seek').value)
    $('back').onclick = () => at(step - 1)
    $('forward').onclick = () => at(step + 1)
    function play() {
        if (timer) return stop()
        if (step === trace.length - 1) at(0)
        $('auto').innerHTML = icon('pause')
        timer = setInterval(() => at(step + 1, false), +$('speed').value)
    }
    $('auto').onclick = play
    $('speed').onchange = () => {
        if (timer) {
            stop()
            play()
        }
    }
    at(step)
}
function showIR() {
    const quads = result.ir,
        lines = result.text.split('\n')
    right.innerHTML =
        `<div class="bar">${group(
            [
                ['quad', '四元式'],
                ['text', '三地址码'],
            ],
            irMode,
        )}<span class="muted">${quads.length} 条指令</span></div>` +
        (irMode === 'quad'
            ? table(
                  ['序号', 'op', 'arg1', 'arg2', 'result', '指令'],
                  quads.map((q, i) => [i + 1, q.op, q.arg1, q.arg2, q.result, lines[i]]),
              )
            : '<div class="scroll"><pre class="raw">' + color(result.text) + '</pre></div>')
    all('[data-mode]', right).forEach(
        (b) =>
            (b.onclick = () => {
                irMode = b.dataset.mode
                draw()
            }),
    )
}
function chars(arr) {
    const chars = arr.sort()
    let ranges = []
    for (let i = 0; i < chars.length; i++) {
        let j = i
        while (
            j + 1 < chars.length &&
            chars[j + 1].charCodeAt(0) === chars[j].charCodeAt(0) + 1 &&
            /[a-zA-Z0-9]/.test(chars[j] + chars[j + 1]) &&
            /^[a-zA-Z0-9]+$/.test(chars[j] + chars[j + 1])
        )
            j++
        if (j - i >= 3) {
            ranges.push(chars[i] + '–' + chars[j])
            i = j
        } else
            ranges.push(
                { ' ': '空格', '\n': '\\n', '\t': '\\t', '\r': '\\r' }[chars[i]] || chars[i],
            )
    }
    return ranges.join(' ')
}
// Follow identical inputs in both machines. State numbers can change after minimization.
function dfaGroups(raw, minimized) {
    const paths = new Map([[raw.start, [minimized.start, '']]])
    const groups = new Map()
    for (const [state, [target, word]] of paths) {
        if (!groups.has(target)) groups.set(target, [])
        groups.get(target).push([state, word])
        for (const [ch, next] of Object.entries(raw.edges[state])) {
            if (!paths.has(next)) paths.set(next, [minimized.edges[target][ch], word + ch])
        }
    }
    return [...groups].sort((a,b) => b[1].length - a[1].length)
}
function showTables() {
    const { slr, dfa, meta } = result
    const options = {
        ...(result.comparison ? {compare: 'DFA 化简对照'} : {}),
        nfa: 'Thompson NFA',
        raw: '子集法 DFA',
        dfa: '最小化 DFA',
        sets: 'FIRST / FOLLOW',
        states: 'LR(0) 项目集',
        action: 'SLR · ACTION',
        goto: 'SLR · GOTO',
        rules: '文法产生式',
        conflict: '冲突处理',
    }
    let head,
        rows = [],
        desc = '',
        m = tableMode
    const c = result.comparison
    const comparing = c && ['compare', 'raw', 'dfa'].includes(m)
    const mapping = comparing ? dfaGroups(meta.raw, dfa) : []
    const merged = mapping.filter(([, states]) => states.length > 1)
    const affected = new Set(merged.flatMap(([target, states]) =>
        m === 'raw' ? states.map(([state]) => state) : [target]))
    if (m === 'compare') {
        head = ['化简前状态', '化简后状态', '接收类别', '到达示例', '处理']
        rows = mapping.map(([target, states]) => [
            states.map(([state]) => state).join('、'), target, dfa.accept[target],
            states.map(([, word]) => word ? JSON.stringify(word) : '起点').join('、'),
            states.length > 1 ? '合并' : '一对一',
        ])
        desc = c.before + ' → ' + c.after + ' 个状态'
    } else if (['dfa', 'raw', 'nfa'].includes(m)) {
        const obj = m === 'dfa' ? dfa : meta[m]
        head = ['状态', '接收类别', '字符', '目标状态']
        for (const [s, row] of Object.entries(obj.edges)) {
            const groups = new Map()
            for (const [c, v] of Object.entries(row)) {
                const k = String(v)
                if (!groups.has(k)) groups.set(k, [])
                groups.get(k).push(c)
            }
            const label = s == obj.start ? '→ ' + s : s
            const epsilon = obj.epsilon?.[s]
            if (epsilon?.length) rows.push([label, obj.accept[s], 'ε', epsilon.join(', ')])
            if (!groups.size && !epsilon?.length) rows.push([label, obj.accept[s], null, null])
            for (const [k, a] of groups) rows.push([label, obj.accept[s], chars(a), k])
        }
        desc = Object.keys(obj.edges).length + ' 个状态'
    } else if (m === 'sets') {
        head = ['非终结符', '可空', 'FIRST', 'FOLLOW']
        rows = meta.sets.map(([n, b, f, o]) => [
            n,
            b ? '是' : '否',
            f.join('  ') || '∅',
            o.join('  ') || '∅',
        ])
    } else if (m === 'states') {
        head = ['状态', '规则', '项目']
        rows = meta.items.flatMap((arr, i) => arr.map(([n, l, r]) => [i, n, l + ' → ' + r]))
        desc = meta.items.length + ' 个状态'
    } else if (m === 'rules') {
        head = ['编号', '左部', '右部']
        rows = Object.entries(slr.rules).map(([k, r]) => [k, r.lhs, r.rhs.join(' ') || 'ε'])
        desc = rows.length + ' 条产生式'
    } else if (m === 'conflict') {
        head = ['状态', '向前看', '候选动作', '选择', '依据']
        rows = slr.resolutions.map((r) => [
            r.state,
            r.lookahead,
            r.candidates.join(' / '),
            r.chosen,
            r.reason,
        ])
        desc = rows.length + ' 处已处理'
    } else {
        head =
            m === 'action' ? ['状态', '终结符', '动作', '含义'] : ['状态', '非终结符', '目标状态']
        for (const [i, line] of Object.entries(slr[m]))
            for (const [k, v] of Object.entries(line)) {
                if (m === 'goto') {
                    rows.push([i, k, v])
                    continue
                }
                const r = slr.rules[v.slice(1)]
                rows.push([
                    i,
                    k,
                    v,
                    r
                        ? r.lhs + ' → ' + (r.rhs.join(' ') || 'ε')
                        : v === 'acc'
                          ? '接受'
                          : '移进到 ' + v.slice(1),
                ])
            }
        desc = rows.length + ' 项'
    }
    right.innerHTML =
        `<div class="bar"><select aria-label="选择分析表" id="matrix">${Object.entries(options)
            .map(([v, t]) => `<option value="${v}">${t}</option>`)
            .join(
                '',
            )}</select><span class="muted">${desc}</span><div class="space"></div><input placeholder="搜索表项" id="filter"></div>` +
        table(head, rows)
    if (comparing) {
        const panel = document.createElement('div')
        panel.className = 'detail dfa-compare'
        const summary = merged.length ? merged.map(([target, states]) =>
            '状态 ' + states.map(([state]) => state).join('、') + ' → ' + target).join('；')
            : '没有可合并的状态'
        panel.innerHTML = group([['compare','合并对照'], ['raw','化简前 · ' + c.before],
            ['dfa','化简后 · ' + c.after]], m) + '<div>' + E(summary) + '</div>'
        right.querySelector('.bar').after(panel)
        panel.querySelectorAll('button').forEach(button => button.onclick = () => {
            tableMode = button.dataset.mode
            draw()
        })
        const lines = all('tbody tr', right)
        lines.forEach((line, i) => {
            const state = m === 'compare' ? rows[i][1] : Number(rows[i][0].replace('→ ', ''))
            line.classList.toggle('dfa-merged', affected.has(state))
        })
        const first = right.querySelector('.dfa-merged')
        if (first && m !== 'compare') {
            const scroll = right.querySelector('.scroll')
            scroll.scrollTop = first.getBoundingClientRect().top - scroll.getBoundingClientRect().top - 65
        }
    }
    $('matrix').value = m
    $('matrix').onchange = (e) => {
        tableMode = e.target.value
        draw()
    }
    const tr = all('tbody tr', right)
    $('filter').oninput = () => {
        const q = $('filter').value.toLowerCase().trim()
        tr.forEach((el, i) => (el.hidden = !rows[i].join(' ').toLowerCase().includes(q)))
    }
}
function menu(anchor, list) {
    const pop = $('popup')
    if (!pop.hidden && pop.anchor === anchor) {
        pop.hidden = true
        return
    }
    pop.anchor = anchor
    pop.replaceChildren()
    for (const [name, act, detail] of list) {
        const el = document.createElement(act ? 'button' : 'small')
        el.textContent = name
        if (detail) {
            const meta = document.createElement('span')
            meta.textContent = detail
            el.append(meta)
        }
        if (act)
            el.onclick = () => {
                pop.hidden = true
                act()
            }
        pop.append(el)
    }
    pop.hidden = false
    const b = anchor.getBoundingClientRect()
    pop.style.top = b.bottom + 5 + 'px'
    pop.style.left = Math.max(6, Math.min(b.left, innerWidth - pop.offsetWidth - 6)) + 'px'
}
document.addEventListener('pointerdown', (e) => {
    const p = $('popup')
    if (!p.contains(e.target) && !p.anchor?.contains(e.target)) p.hidden = true
})
function loadFile(i, name, source) {
    if (session) return toast('请先退出规则实验')
    if (busy) return
    if (baseline[i] !== texts[i] && !confirm('当前文件有未保存的修改，确认替换？')) return
    if (!i) filename = name
    texts[i] = baseline[i] = source.replace(/\r\n?/g, '\n')
    positions[i] = 0
    mark = null
    switchFile(i)
    ed.scrollTop = 0
    invalidate()
    if (!i && source) {
        view = 'tree'
        treeMode = 'AST'
        execute()
    }
}
const titles = {
    smoke: '运算优先级',
    demo: '循环与分支',
    nearest_else: '悬空 else',
    blocks: '嵌套语句块',
    associativity: '结合性与括号',
    comparisons: '关系运算',
    keywords: '标识符与关键字',
    whitespace: '空白程序',
    illegal: '非法字符',
    bang: '孤立感叹号',
    chain: '连续比较',
    comma: '逗号声明',
    semicolon: '缺少分号',
    paren: '缺少右括号',
    missing_brace: '缺少右花括号',
    orphan_else: '孤立 else',
    unary: '一元负号',
}
$('examples').onclick = () =>
    menu($('examples'), [
        ['新建源文件', () => loadFile(0, 'main.mc', '')],
        ['平方和示例', () => loadFile(0, 'main.mc', starter)],
        ...['ok', 'lex', 'parse'].flatMap((k) => [
            [{ ok: '合法程序', lex: '词法反例', parse: '语法反例' }[k]],
            ...examples
                .filter((e) => e[1] === k)
                .map(([name, _, src]) => [
                    titles[name] || name,
                    () => loadFile(0, name + '.mc', src),
                    name + '.mc',
                ]),
        ]),
    ])
$('open').onclick = () => $('upload').click()
$('upload').onchange = async (e) => {
    const f = e.target.files[0]
    if (!f) return
    e.target.value = ''
    if (f.size > 140000) return toast('文件过大')
    try {
        const value = new TextDecoder('utf-8', { fatal: true }).decode(await f.arrayBuffer())
        loadFile(/\.lex$/i.test(f.name) ? 1 : /\.cfg$/i.test(f.name) ? 2 : 0, f.name, value)
    } catch {
        toast('请打开 UTF-8 文本文件')
    }
}
function download(name, data) {
    const link = document.createElement('a')
    const url = URL.createObjectURL(new Blob([data]))
    link.href = url
    link.download = name
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 30000)
}
function saveFile() {
    download([filename, 'mini-c.lex', 'mini-c.cfg'][file], texts[file])
    baseline[file] = texts[file]
    flags()
}
$('save').onclick = () =>
    menu($('save'), [
        ['当前文件', saveFile],
        ...(result.archive
            ? [
                  [
                      '全部输入与产物 (.zip)',
                      () =>
                          download(
                              'mini-C.zip',
                              Uint8Array.from(atob(result.archive), (c) => c.charCodeAt(0)),
                          ),
                  ],
              ]
            : []),
        ...(right.querySelector('.world')
            ? [
                  [treeMode + ' 图形 (.svg)', () => saveDrawing(false)],
                  [treeMode + ' 高清图片 (.png)', () => saveDrawing(true)],
              ]
            : []),
        ...(result.ast ? [['编译器原图 (.svg)', () => download('ast.svg', result.svg)]] : []),
        ...(result.ir ? [['三地址码 (.txt)', () => download('ir.txt', result.text)]] : []),
        ...['tokens', 'cst', 'ast', 'ir', 'diagnostics', 'dfa', 'slr', 'manifest']
            .filter((k) => result[k])
            .map((k) => [
                k + '.json',
                () => download(k + '.json', JSON.stringify(result[k], null, 2) + '\n'),
            ]),
    ])
$('more').onclick = () =>
    menu($('more'), [
        ['新建源文件', () => loadFile(0, 'main.mc', '')],
        ['保存当前文件', saveFile, 'Ctrl S'],
        ['恢复默认词法规则', () => loadFile(1, 'mini-c.lex', original[0])],
        ['恢复默认文法', () => loadFile(2, 'mini-c.cfg', original[1])],
    ])
document.onkeydown = (e) => {
    if (e.key === 'Escape') {
        $('popup').hidden = true
        if (document.body.classList.contains('large')) expand()
    }
    if (e.ctrlKey || e.metaKey) {
        if (e.key === 'Enter') {
            e.preventDefault()
            execute()
        }
        if (e.key === 's') {
            e.preventDefault()
            saveFile()
        }
    }
}
window.addEventListener('beforeunload', (e) => {
    if (texts.some((t, i) => t !== baseline[i])) {
        e.preventDefault()
        e.returnValue = true
    }
})
for (const k of ['vbar', 'hbar']) {
    const bar = $(k)
    bar.onpointerdown = (e) => {
        bar.setPointerCapture(e.pointerId)
        const b = $('left').getBoundingClientRect()
        bar.onpointermove = (ev) => {
            if (k === 'vbar')
                document.body.style.setProperty(
                    '--split',
                    Math.min(innerWidth * 0.6, Math.max(315, ev.clientX)) + 'px',
                )
            else {
                $('console').classList.remove('closed')
                document.body.style.setProperty(
                    '--lower',
                    Math.min(b.height * 0.75, Math.max(72, b.bottom - ev.clientY)) + 'px',
                )
            }
            sync()
        }
        bar.onlostpointercapture = () => (bar.onpointermove = null)
    }
}
async function init() {
    const config = await (await fetch('/inputs')).json()
    examples = config.examples
    original = config.rules
    const demo = examples.find(([id]) => id === 'demo')
    filename = demo ? 'demo.mc' : 'main.mc'
    texts = [demo?.[2] ?? starter, ...original]
    baseline.splice(0, 3, ...texts)
    switchFile(0)
    execute()
}
init().catch(() => status('bad', '无法读取工作台配置'))

// 对一个词首展开 ε 闭包，按相同字符推进三张自动机表。
function automata(word) {
    const { nfa, raw } = result.meta,
        dfa = result.dfa
    function closure(states) {
        const seen = new Set(states)
        for (const q of seen) for (const next of nfa.epsilon[q] || []) seen.add(next)
        return Array.from(seen).sort((a, b) => a - b)
    }
    let active = closure([nfa.start]),
        before = raw.start,
        after = dfa.start
    const path = []
    for (const char of ['', ...word]) {
        if (char) {
            active = closure(active.flatMap((q) => nfa.edges[q][char] || []))
            before = raw.edges[before]?.[char]
            after = dfa.edges[after]?.[char]
        }
        const candidates = active
            .filter((s) => nfa.accept[s] != null)
            .sort((a, b) => nfa.priority[a] - nfa.priority[b])
        path.push({ char, active, before, after, candidates, winner: dfa.accept[after] })
        if (after == null) break
    }
    return path
}
function probe() {
    const nfa = result.meta.nfa
    const input = $('word')
    let rows = [],
        i = 0
    function update(k) {
        i = Math.max(0, Math.min(k, rows.length - 1))
        const r = rows[i]
        $('index').textContent = i + ' / ' + (rows.length - 1)
        $('prevChar').disabled = i === 0
        $('nextChar').disabled = i === rows.length - 1
        const finals = rows.slice(0, i + 1).filter((v) => v.winner)
        const accepted = finals.at(-1)
        const end = accepted ? rows.indexOf(accepted) : 0
        const winner = accepted
            ? accepted.winner + '  ' + JSON.stringify([...input.value].slice(0, end).join(''))
            : '无'
        $('states').innerHTML = rows
            .map(
                (v, j) =>
                    `<button data-j="${j}" class="${i === j ? 'here' : ''} ${v.winner ? 'accept' : ''}">${j ? '<span>' + E(v.char === ' ' ? '␣' : v.char) + '</span>' : ''}<b>${v.after ?? '∅'}</b><small>${E(v.winner ?? (j === 0 ? '起点' : v.after == null ? '停止' : '未接收'))}</small></button>`,
            )
            .join('')
        const rail = $('states')
        const cur = rail.querySelector('.here')
        rail.scrollLeft = cur.offsetLeft - rail.clientWidth / 2 + cur.offsetWidth / 2
        rail.querySelectorAll('button').forEach((b) => (b.onclick = () => update(+b.dataset.j)))
        $('probeInfo').innerHTML =
            `<div class="detail"><div><small>NFA 闭包</small>{ ${r.active.join(', ')} }</div><div><small>DFA</small>化简前 ${r.before ?? '∅'}　 →　 化简后 ${r.after ?? '∅'}</div><div><small>最长接收</small><b>${E(winner)}</b></div></div>` +
            table(
                ['候选类别', 'NFA 接收态', '优先级', '处理'],
                r.candidates.map((s) => [
                    nfa.accept[s],
                    s,
                    nfa.priority[s],
                    result.dfa.skip.includes(nfa.accept[s]) ? 'skip' : 'keep',
                ]),
            )
    }
    function compute() {
        rows = automata(input.value)
        update(rows.length - 1)
    }
    input.oninput = compute
    $('prevChar').onclick = () => update(i - 1)
    $('nextChar').onclick = () => update(i + 1)
    compute()
}
function lexical() {
    if (!result.dfa) return showTokens()
    const mode = result.tokens ? 'list' : 'path'
    const entries = [
        ['list', 'Token 序列'],
        ['path', '单词推演'],
    ]
    function render(which) {
        if (which === 'list') showTokens()
        else {
            right.innerHTML = `<div class="bar"><strong>单词推演</strong></div><section class="scroll"><div class="stepbar"><input id="word" maxlength="80" value="intx" aria-label="试读词素"><button id="prevChar" title="退一个字符">${icon('prev')}</button><span id="index"></span><button id="nextChar" title="读一个字符">${icon('next')}</button></div><div id="states"></div><div id="probeInfo"></div></section>`
            focusToken(null)
            probe()
        }
        right.querySelector('.bar strong').outerHTML = group(entries, which)
        all('[data-mode]', right).forEach((b) => {
            b.disabled = b.dataset.mode === 'list' && !result.tokens
            b.onclick = () => render(b.dataset.mode)
        })
    }
    render(mode)
}

// 导出当前展开的树。去除屏幕平移和缩放，保留节点、连接线与选中路径。
async function saveDrawing(png) {
    const world = right.querySelector('.world')
    if (!world) return
    const { x, y, width, height } = world.getBBox()
    const w = Math.ceil(width) + 64,
        h = Math.ceil(height) + 64
    const body = world.cloneNode(true)
    body.removeAttribute('transform')
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="${x - 32} ${y - 32} ${w} ${h}"><style>
    text{font:bold 15px Consolas,monospace;text-anchor:middle}
    .box{stroke-width:1.25}
    .edges path{fill:none;stroke:#93a1b1;stroke-width:1.5}
    .edges path.hot,.hot .box{stroke:#e95c24;stroke-width:2.3}
    </style>${body.outerHTML}</svg>`
    const name = filename.replace(/\.[^.]+$/, '') + '-' + treeMode
    if (!png) return download(name + '.svg', svg)
    const image = new Image()
    image.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg)
    try {
        await image.decode()
        const resolution = Math.min(3, 7500 / w, 7500 / h, Math.sqrt(22000000 / (w * h)))
        const canvas = document.createElement('canvas')
        canvas.width = Math.floor(w * resolution)
        canvas.height = Math.floor(h * resolution)
        const context = canvas.getContext('2d')
        context.drawImage(image, 0, 0, canvas.width, canvas.height)
        canvas.toBlob((blob) => (blob ? download(name + '.png', blob) : toast('请使用 SVG 导出')))
    } catch {
        toast('图片过大，请使用 SVG 导出')
    }
}

// Run examples with copies of the shipped rules. Preserve the user's workspace.
let session = null
function labRules(test) {
    if (!test.scan) return [...original]
    return [original[0].split('\n').filter(line => /^(int|IDENT) +keep /.test(line)).join('\n'), original[1]]
}
const prioritySwap = {
    scan: true,
    file: 0, pattern: /^int +keep +int$/m, second: /^IDENT +keep +.+$/m,
}
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b)
const shifted = d => d.slr?.resolutions.length === 1 && d.slr.resolutions[0].lookahead === 'else'
    && d.slr.resolutions[0].chosen.startsWith('s')
function comparisonText(d) {
    const c = d.comparison
    return c ? 'DFA 状态 ' + c.before + ' → ' + c.after + '，Token 或首条诊断一致 ' + c.passed + '/' + c.total : '未完成扫描'
}
const lexLabs = [
    {
        ...prioritySwap, title: '同长优先级', source: 'int',
        note: '交换 int 与 IDENT，int 将被识别为 IDENT。',
        check: (a,b) => !a.error && a.tokens[0].kind === 'int' && b.tokens?.[0].kind === 'IDENT'
            && !b.error,
    },
    {
        ...prioritySwap, title: '最长匹配', source: 'intx',
        note: '两种顺序都应把 intx 识别为一个 IDENT。',
        check: (a,b) => !a.error && !b.error && same(a.tokens,b.tokens)
            && b.tokens[0].kind === 'IDENT' && b.tokens[0].lexeme === 'intx',
    },
    {
        title: '空串检查', file: 0, source: 'write(1);',
        pattern: /^NUMBER +keep +.+$/m, change: 'NUMBER     keep   a*',
        note: 'a* 可匹配空串，应在生成阶段被拒绝。',
        check: (a,b) => !a.error && b.error?.stage === 'lexer_gen' && b.error.message.includes('空串'),
    },
    {
        title: '终结符覆盖', file: 0, source: 'write(1);',
        pattern: /^; +keep +;$/m, change: ';          skip   ;',
        note: '跳过分号后，生成器应指出缺失的分号及相关产生式。',
        check: (a,b) => !a.error && b.error?.stage === 'load' && b.error.message.includes(';')
            && b.error.message.includes('20'),
    },
    {
        title: 'DFA 化简等价性', file: 0, source: 'int intx = 1;', compare: true,
        note: '点「编译」查看合并的状态，再切换化简前、后两张表。',
        check: (_,b) => !b.error && b.comparison?.passed > 0 && b.comparison.passed === b.comparison.total,
    },
]
const syntax = [
    {
        title: '交换产生式 1、2', file: 1, source: 'write(1);',
        pattern: /^\(1\) .+$/m, second: /^\(2\) .+$/m,
        note: '只换书写顺序，可空集合、FIRST 和 FOLLOW 应保持一致。',
        check: (a,b) => !a.error && !b.error && same(a.meta.sets,b.meta.sets),
    },
    {
        title: '交换产生式 16、17', file: 1, source: 'if (1) if (0) write(1); else write(2);',
        pattern: /^\(16\) .+$/m, second: /^\(17\) .+$/m,
        note: '只换书写顺序，仍应只有一处 else 冲突并选择移进。',
        check: (a,b) => !a.error && !b.error && shifted(a) && shifted(b),
    },
]
const [keyword, subtraction, conflict] = [
    {
        title: '替换输出关键字', note: '将匹配文字改为 print，输出类别仍为 write。', source: 'print(1);', file: 0,
        pattern: /^write\s+keep\s+write[ \t]*$/m, change: 'write      keep   print',
        check: (a, b) => parseAt(a, 6, '(') && a.tokens?.[0].kind === 'IDENT'
            && !b.error && b.tokens?.[0].kind === 'write' && b.text?.trim() === 'write 1' && same(a.slr, b.slr),
    },
    {
        title: '删除减法产生式', note: '减号应被拒绝，第 31 条仍为 AddExpr → Term。', source: 'write(5-1);', file: 1,
        pattern: /^\(30\) AddExpr -> AddExpr - Term[ \t]*$/m, change: '',
        check: (a, b) => !a.error && a.text?.includes('5 - 1') && parseAt(b, 8, '-')
            && a.tokens?.[3].kind === '-' && JSON.stringify(a.tokens) === JSON.stringify(b.tokens)
            && same(b.slr.rules[31], a.slr.rules[31]) && counts(a) === '37 / 77' && counts(b) === '36 / 75',
    },
    {
        title: '删除 else 冲突处理声明', note: '应报告第 16 条与 else 的冲突。', file: 1,
        pattern: /^@resolve 16 else shift[ \t]*$/m, change: '',
        check: (a, b) => !a.error && a.slr?.resolutions.some(r => r.state === 70
            && r.lookahead === 'else' && r.chosen === 's75' && r.candidates.includes('r16'))
            && !b.slr && b.error?.stage === 'parser_gen'
            && ['70', 'else', 'r16', 's75'].every(x => b.error.message.includes(x)),
    },
]
const groups = [
    ['词法分析 · 表 9', lexLabs],
    ['语法分析 · 表 10', [subtraction, ...syntax, conflict]],
    ['补充示例', [keyword]],
]
function editedRule(test, rule) {
    if (!test.second) return rule.replace(test.pattern, () => test.change)
    const first = rule.match(test.pattern)
    const second = rule.match(test.second)
    if (!first || !second) throw Error('未找到交换的规则')
    return rule.slice(0,first.index) + second[0] + rule.slice(first.index + first[0].length,second.index)
        + first[0] + rule.slice(second.index + second[0].length)
}
function parseAt(d, column, found) {
    const e = d.error
    return e?.stage === 'parse' && e.line === 1 && e.column === column && e.found === found && !d.ir
}
function counts(d) {
    return d.slr ? Object.keys(d.slr.rules).length + ' / ' + d.meta.items.length : '—'
}
async function referenceResult(test) {
    const response = await fetch(test.scan ? '/scan' : '/compile', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify([texts[0], ...labRules(test)]),
    })
    const data = await response.json()
    if (!response.ok || data.error?.stage === 'engine')
        throw Error(data.error?.message || '工作台请求失败')
    return data
}
function experimentSummary(test, d, changed) {
    const error = d.error
    const token = d.tokens?.[0]
    if (test.scan && token) {
        const order = changed ? 'IDENT 优先' : 'int 优先'
        return order + ' · ' + token.lexeme + ' → ' + token.kind + '（' + (d.tokens.length - 1) + ' 个词素）'
    }
    if (test === keyword && token)
        return token.lexeme + ' → ' + token.kind + ' · ' + (error ? error.message : d.text.trim())
    if (test === subtraction && d.slr) {
        const rule = d.slr.rules[31]
        const status = error ? '第 ' + error.column + ' 列拒绝 ' + error.found : d.text.split('\n')[0]
        return Object.keys(d.slr.rules).length + ' 条产生式 · ' + d.meta.items.length + ' 个状态 · '
            + status + (rule ? ' · (31) ' + rule.lhs + ' → ' + rule.rhs.join(' ') : '')
    }
    if (error) return error.message
    if (test === syntax[0]) {
        const sets = d.meta.sets
        const count = i => sets.reduce((n, row) => n + row[i].length, 0)
        return (changed ? '2、1' : '1、2') + ' · 可空 ' + sets.filter(row => row[1]).length
            + ' · FIRST 共 ' + count(2) + ' 项 · FOLLOW 共 ' + count(3) + ' 项'
    }
    if (test === syntax[1] || test === conflict) {
        const rows = d.slr.resolutions
        const order = test === conflict ? '@resolve' : changed ? '17、16' : '16、17'
        return order + ' · ' + rows.length + ' 处冲突 ' + rows.map(r =>
            '状态 ' + r.state + ' · ' + r.lookahead + ' · ' + r.candidates.join('/') + ' → ' + r.chosen).join('，')
    }
    return test === lexLabs[2] ? 'NUMBER 匹配 [0-9]+ · 建表成功 · ' + d.text.trim()
        : '分号 keep · 识别 ' + d.tokens.filter(t => t.kind === ';').length + ' 个分号 · ' + d.text.trim()
}
function showExperimentResult(only) {
    const {test, pair, modified, restored} = session
    const note = $('expNote')
    $('ruleDiff').hidden = true
    if (test.compare && result.comparison) {
        note.textContent = comparisonText(result)
        return
    }
    if (only || test.compare || result.error?.stage === 'engine') {
        note.textContent = result.error ? result.error.message : '已建表，请点击「编译」。'
        return
    }
    if (texts.some((text,i) => text !== baseline[i])) {
        note.textContent = '本次使用手动编辑内容，请查看实际输出。'
        return
    }
    if (modified && !pair) {
        note.textContent = '原规则对照请求失败，请重新编译。'
        return
    }
    const before = pair?.before || result
    const after = pair?.after
    const show = (id, title, text, current) => {
        const el = $(id)
        const label = document.createElement('strong')
        label.textContent = title
        el.classList.toggle('current', current)
        el.replaceChildren(label, text)
    }
    show('originalResult', restored ? '复原后' : '原规则', experimentSummary(test, before, false), !modified)
    show('modifiedResult', '修改后', after ? experimentSummary(test, after, true) : '等待修改并编译', modified)
    $('ruleDiff').hidden = false
    if (!after) note.textContent = '当前为原规则。点击「修改规则」后再编译。'
    else if (!test.check(before, after)) note.textContent = '结果与预期不符，请查看输出。'
    else if (!modified) note.textContent = test === keyword
        ? '已复原。原规则将 print 识别为 IDENT，第 6 列报错。'
        : '已复原并通过。右侧保留上一次修改结果供对照。'
    else note.textContent = '当前为修改后。' + (test === syntax[0]
        ? '逐项对比，可空集合、FIRST、FOLLOW 完全一致。' : test.note)
}
function labControls(disabled) {
    for (const id of ['modifyRule', 'restoreRule', 'leaveLab', 'labs']) $(id).disabled = disabled
}
function openLab(test) {
    if (busy || !original.length) return toast('请等待工作台就绪')
    stop()
    if (session && !leaveLab()) return
    positions[file] = ed.scrollTop
    session = {
        test, texts, filename, file, result, view, treeMode, tableMode, irMode, trace, step,
        mark, dirty, logText, positions: [...positions], baseline: [...baseline],
        fields: ['status', 'stats', 'log', 'consoleTitle'].map(id => $(id).cloneNode(true)),
        closed: $('console').classList.contains('closed'),
    }
    $('experiment').hidden = false
    $('console').classList.remove('closed')
    $('expName').textContent = test.title
    $('modifyRule').hidden = $('restoreRule').hidden = !!test.compare
    texts = [test.source || examples.find(e => e[0] === 'demo')[2], ...labRules(test)]
    filename = test.source ? 'experiment.mc' : 'demo.mc'
    baseline.splice(0, 3, ...texts)
    positions.fill(0)
    switchFile(0)
    stageRule(false, true)
}
function stageRule(modify, initial = false) {
    if (busy || !session) return
    if (document.body.classList.contains('large')) expand()
    const test = session.test
    const rules = labRules(test)
    const rule = rules[test.file]
    const match = test.compare ? [] : rule.match(test.pattern)
    if (!match) return toast('未找到目标规则')
    if (!initial && texts.slice(1).some((v,i) => v !== baseline[i+1])
        && !confirm('将替换手动编辑的实验规则，继续？')) return
    texts.splice(1, 2, ...rules)
    if (modify) texts[test.file + 1] = editedRule(test, rule)
    baseline.splice(1, 2, ...texts.slice(1))
    view = 'tree'
    treeMode = 'AST'
    step = 0
    dirty = false
    mark = null
    switchFile(0)
    invalidate()
    session.modified = modify
    session.restored = !initial && !modify
    $('ruleDiff').hidden = true
    if (initial) {
        $('expNote').textContent = (test.compare ? '' : '点「修改规则」。') + test.note
        return
    }
    const line = rule.slice(0, match.index).split('\n').length
    const removed = modify && !test.second && !test.change ? match[0] : ''
    const ruleAction = removed ? 'deleted' : modify ? 'changed' : 'restored'
    locate({line, column: 1, lexeme: texts[test.file + 1].split('\n')[line-1]}, test.file + 1, false,
        {ruleAction, removed, second: test.second && (modify ? match[0] : rule.match(test.second)[0])})
    const action = removed ? '已删除（划线为原文）' : modify ? '已修改' : '已复原'
    $('expNote').textContent = '第 ' + line + ' 行' + action + '，请点「编译」。' + (modify ? test.note : '')

}
function leaveLab() {
    if (!session || busy) return false
    if (texts.some((v,i) => v !== baseline[i]) && !confirm('退出会丢弃实验中的手动编辑，继续？')) return false
    const saved = session
    session = null
    stop()
    $('experiment').hidden = true
    ;({texts, filename, file, result, view, treeMode, tableMode, irMode, trace, step, mark, dirty, logText} = saved)
    baseline.splice(0,3,...saved.baseline)
    positions.splice(0,3,...saved.positions)
    $('console').classList.toggle('closed', saved.closed)
    for (const el of saved.fields) {
        $(el.id).innerHTML = el.innerHTML
        $(el.id).className = el.className
    }
    $('copy').disabled = !logText
    ed.scrollTop = saved.positions[file]
    switchFile(file)
    draw()
    return true
}
$('modifyRule').onclick = () => stageRule(true)
$('restoreRule').onclick = () => stageRule(false)
$('leaveLab').onclick = leaveLab
$('labs').onclick = () => {
    menu($('labs'), [
        ...groups.flatMap(([name, tests]) => [[name], ...tests.map(test => [test.title, () => openLab(test)])]),
    ])
}
