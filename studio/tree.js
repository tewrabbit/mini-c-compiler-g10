// 按层比较相邻子树的左右边界，给不同宽度的节点留出间距。
function placeTree(root, children, measure) {
    function layout(data, depth) {
        const node = { data, depth, width: measure(data), offset: 0, kids: [] }
        const lo = [],
            hi = []
        for (const sub of children(data)) {
            const child = layout(sub, depth + 1)
            let shift = 0
            for (let j = 0; j < Math.min(hi.length, child.lo.length); j++)
                shift = Math.max(shift, hi[j] + 24 - child.lo[j])
            child.offset = shift
            child.lo.forEach((v, j) => {
                lo[j] = Math.min(lo[j] ?? Infinity, v + shift)
                hi[j] = Math.max(hi[j] ?? -Infinity, child.hi[j] + shift)
            })
            node.kids.push(child)
        }
        const center = (node.kids.at(-1)?.offset || 0) / 2
        node.kids.forEach((c) => (c.offset -= center))
        node.lo = [-node.width / 2, ...lo.map((v) => v - center)]
        node.hi = [node.width / 2, ...hi.map((v) => v - center)]
        return node
    }
    const top = layout(root, 0),
        list = []
    function visit(n, x, parent) {
        n.x = x + n.offset
        n.y = n.depth * 99 + 24
        n.parent = parent
        n.index = list.length
        list.push(n)
        for (const c of n.kids) visit(c, n.x, n)
    }
    visit(top, -Math.min(...top.lo))
    return {
        list,
        width: Math.max(...top.hi) - Math.min(...top.lo),
        height: top.hi.length * 99 - 51,
    }
}

function treeView(root, cst, host, focus) {
    const folded = new Set()
    const colors = {
        root: ['#202b37', '#202b37', '#fff', '#465463'],
        statement: ['#edf4ff', '#93b5e9', '#245593', '#d5e6ff'],
        operator: ['#fff2e7', '#e5a77f', '#a33b0b', '#ffdbc1'],
        name: ['#e8f6f1', '#7abda7', '#15634d', '#c9ecdf'],
        number: ['#f4f3f9', '#bcb5d5', '#594b80', '#e4e0f1'],
        grammar: ['#fff', '#b7c4ce', '#314352', '#e8edf1'],
    }
    const labels = new Map()
    function label(d) {
        if (labels.has(d)) return labels.get(d)
        let kind = d.kind,
            value = d.value,
            at = d.at
        if (cst) {
            if (d.token != null) {
                const t = result.tokens[d.token]
                kind = t.kind
                value = t.kind === t.lexeme ? null : t.lexeme
                at = d.token
            } else {
                kind = result.slr.rules[d.rule].lhs
                value = 'r' + d.rule
                at = (d.children || []).map((child) => label(child).at).find((v) => v != null)
            }
        }
        const group =
            d === root
                ? 'root'
                : cst
                  ? d.token == null
                      ? 'grammar'
                      : 'name'
                  : { Binary: 'operator', Identifier: 'name', Number: 'number' }[kind] ||
                    'statement'
        const badge = value == null ? '' : String(value)
        const val = badge.length > 17 ? badge.slice(0, 15) + '…' : badge
        const name = kind.length > 24 ? kind.slice(0, 23) + '…' : kind
        const vw = val ? Math.max(27, [...val].length * 9 + 13) : 0
        const info = {
            name,
            val,
            at,
            group,
            vw,
            width: Math.max(76, name.length * 9.2 + 31 + vw),
            title: kind + (badge ? '  ' + badge : ''),
        }
        labels.set(d, info)
        return info
    }
    const svg = host.querySelector('svg'),
        world = host.querySelector('.world')
    let tree,
        z = 1,
        x = 0,
        y = 0,
        auto = true,
        selected = null,
        drag,
        lastClick
    function draw() {
        tree = placeTree(
            root,
            (d) => (folded.has(d) ? [] : d.children || []),
            (d) => label(d).width,
        )
        let edges = '',
            nodes = ''
        for (const n of tree.list) {
            const p = n.parent,
                { name, val, vw, width, title, group } = label(n.data)
            const [fill, stroke, ink, tag] = colors[group]
            if (p) {
                const mid = (p.y + n.y) / 2
                edges +=
                    '<path data-edge="' +
                    n.index +
                    '" d="M' +
                    p.x +
                    ' ' +
                    (p.y + 22) +
                    ' C ' +
                    p.x +
                    ' ' +
                    (mid + 10) +
                    ' ' +
                    n.x +
                    ' ' +
                    (mid - 10) +
                    ' ' +
                    n.x +
                    ' ' +
                    (n.y - 22) +
                    '"/>'
            }
            const a = -width / 2
            nodes +=
                '<g class="vertex" data-node="' +
                n.index +
                '" tabindex="0" role="button" transform="translate(' +
                n.x +
                ' ' +
                n.y +
                ')"><title>' +
                E(title) +
                (n.data.children?.length ? ' · 双击折叠或展开' : '') +
                '</title>' +
                '<rect class="box" x="' +
                a +
                '" y="-22" width="' +
                width +
                '" height="44" rx="8" stroke="' +
                stroke +
                '" fill="' +
                fill +
                '"/>' +
                '<text x="' +
                -vw / 2 +
                '" y="5" fill="' +
                ink +
                '">' +
                E(name) +
                '</text>' +
                (val
                    ? '<rect x="' +
                      (width / 2 - vw - 8) +
                      '" y="-14" width="' +
                      vw +
                      '" height="28" rx="5" fill="' +
                      tag +
                      '"/><text x="' +
                      (width / 2 - vw / 2 - 8) +
                      '" y="5" fill="' +
                      ink +
                      '">' +
                      E(val) +
                      '</text>'
                    : '') +
                (folded.has(n.data)
                    ? '<circle cy="23" r="10" fill="#243247"/><text y="28" fill="white">+</text>'
                    : '') +
                '</g>'
        }
        world.innerHTML = '<g class="edges">' + edges + '</g>' + nodes
        host.querySelector('.ncount').textContent = tree.list.length + ' 个节点'
    }
    function apply() {
        world.setAttribute('transform', 'translate(' + x + ' ' + y + ') scale(' + z + ')')
        host.querySelector('.scale').textContent = Math.round(z * 100) + '%'
    }
    function fit() {
        auto = true
        z = Math.max(
            0.001,
            Math.min(
                1.25,
                (svg.clientWidth - 64) / tree.width,
                Math.max(48, svg.clientHeight - 150) / tree.height,
            ),
        )
        x = (svg.clientWidth - tree.width * z) / 2
        y = (svg.clientHeight - tree.height * z) / 2 + 2
        apply()
    }
    function zoom(f, cx = svg.clientWidth / 2, cy = svg.clientHeight / 2) {
        auto = false
        const next = Math.max(0.01, Math.min(4, z * f))
        x = cx - ((cx - x) * next) / z
        y = cy - ((cy - y) * next) / z
        z = next
        apply()
    }
    function select(el) {
        world.querySelectorAll('.hot').forEach((s) => s.classList.remove('hot'))
        selected = el ? tree.list[el.dataset.node] : null
        if (!selected) {
            focus(null)
            return
        }
        focus(label(selected.data).at)
        for (let n = selected; n; n = n.parent) {
            world.querySelector('[data-node="' + n.index + '"]').classList.add('hot')
            world.querySelector('[data-edge="' + n.index + '"]')?.classList.add('hot')
        }
    }
    function collapse(el) {
        if (!el) return
        const d = tree.list[el.dataset.node].data
        if (!d.children?.length) return
        folded.has(d) ? folded.delete(d) : folded.add(d)
        draw()
        fit()
    }
    svg.onpointerdown = (e) => {
        if (e.button !== 0) return
        drag = { x: e.clientX, y: e.clientY, ox: x, oy: y, el: e.target.closest('.vertex') }
        svg.setPointerCapture(e.pointerId)
    }
    svg.onpointermove = (e) => {
        if (!drag) return
        const dx = e.clientX - drag.x,
            dy = e.clientY - drag.y
        if (Math.abs(dx) + Math.abs(dy) > 3 || drag.moved) {
            drag.moved = true
            auto = false
            x = drag.ox + dx
            y = drag.oy + dy
            apply()
        }
    }
    svg.onpointercancel = () => (drag = null)
    svg.onpointerup = (e) => {
        if (drag && !drag.moved) {
            if (lastClick?.el === drag.el && e.timeStamp - lastClick.time < 380) {
                collapse(drag.el)
                lastClick = null
            } else {
                select(drag.el)
                lastClick = { el: drag.el, time: e.timeStamp }
            }
        }
        drag = null
    }
    svg.onkeydown = (e) => {
        if (e.key === 'Enter') select(e.target.closest('.vertex'))
    }
    svg.addEventListener(
        'wheel',
        (e) => {
            e.preventDefault()
            const b = svg.getBoundingClientRect()
            zoom(Math.exp(-Math.sign(e.deltaY) * 0.14), e.clientX - b.x, e.clientY - b.y)
        },
        { passive: false },
    )
    for (let b of host.querySelectorAll('[data-z]'))
        b.onclick = () => {
            const v = b.dataset.z
            if (v === 'fit') fit()
            else if (v === 'reset') {
                folded.clear()
                draw()
                fit()
            } else zoom(v === '1' ? 1 / z : Number(v))
        }
    draw()
    fit()
    const observer = new ResizeObserver(() => {
        if (auto) fit()
    })
    observer.observe(svg)
    return () => observer.disconnect()
}
