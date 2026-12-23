import { e, SWATCHES } from './ui.js'

// All points below are in mm, viewed from the light-facing side. Card art is illustrative.
export function layout(model) {
  const [w, card] = model.startsWith('EF47') ? [47, 120] : [50, 100]
  const side = /[DE]$/.test(model)
  const h = card + (model.endsWith('D') ? 14 : 0)
  // E1's second pair clears the key routing on both pass widths.
  const rows = model.endsWith('E')
    ? [11, 30, h / 2 - 1, 11 + (3 * (h - 24)) / 4, h - 13]
    : Array.from({ length: 5 }, (_, i) => (side ? 12 + ((h - 33) * i) / 4 : 13 + ((h - 30) * i) / 4))
  const edge = side ? 1 : 5.5
  const dots = Array.from({ length: 10 }, (_, i) => [i < 5 ? w - edge : edge, rows[Math.min(i, 9 - i)]])
  return { w, h, dots, card, side }
}
function contours(w, h) {
  // An original print made of cross-sections of two peaks.
  let result = ''
  for (let i = 0; i < 31; i++) {
    const points = []
    for (let j = 0; j <= 42; j++) {
      const x = (w * j) / 42
      const y =
        h * 0.59 +
        i * 0.93 -
        19 * Math.exp(-((x - 29 + i * 0.24) ** 2) / 94) * Math.cos(i * 0.032) -
        8 * Math.exp(-((x - 10 - i * 0.12) ** 2) / 32) +
        Math.sin((i + x) * 0.38) * 0.59 +
        Math.sin(i * 0.4) * 0.36
      points.push(x.toFixed(2) + ',' + y.toFixed(2))
    }
    result += `<polyline points="${points.join(' ')}" fill="none" stroke="${i % 6 === 0 ? '#fff' : '#abebee'}" stroke-opacity="${0.93 - 0.019 * i}" stroke-width="${i % 6 === 0 ? 0.24 : 0.14}"/>`
  }
  return result
}
function textile(w) {
  const x = w / 2
  return `<g transform="translate(${x} 0)"><path d="M-4 -5L-16 -31h7L3 -6" fill="#db5329" stroke="#ffa26b" stroke-width=".4"/>
    <path d="M-2 -5l5-30h7L4-4" fill="#ff7037" stroke="#ffa773" stroke-width=".4"/>
    <path d="M-1 -5l5-29 M3-5l5-29" stroke="#ac3515" stroke-width=".23" stroke-dasharray=".6 .45"/>
    <rect x="-4.3" y="-7" width="9" height="4" rx=".6" fill="#35404a" stroke="#aeb9ba" stroke-width=".4"/>
    <path d="M-3.4 -3.3v3q0 5 3.4 5t3.4-5v-3" fill="none" stroke="#273131" stroke-width="1.8"/>
    <path d="M-3.4 -3.3v3q0 5 3.4 5t3.4-5v-3" fill="none" stroke="#c4cecd" stroke-width="1.2"/>
    <path d="M-3.4 -3.3v3q0 5 3.4 5t3.4-5v-3" fill="none" stroke="#fff" stroke-width=".26"/>
  </g>`
}
export function badge(model = 'AK50', color = 1, id = 'badge', lit = true) {
  const { w, h, dots, side } = layout(model)
  const W = w - 4,
    H = h - 4,
    mid = w / 2,
    ink = SWATCHES[color] || '#34c7ce'
  const unlit = lit ? '' : ' off'
  const bars = [
    1, 0.4, 0.4, 0.8, 0.4, 1, 0.5, 1.1, 1, 0.3, 1, 0.4, 0.4, 1, 0.3, 0.6, 1, 0.8, 1, 0.4, 0.4, 1, 0.8, 1, 0.4,
    0.6, 0.4, 0.7, 0.5, 0.8,
  ]
  let x = 9
  return `<svg role="img" aria-label="${e(model)} 挂件外观示意" class="pass-art${unlit}" viewBox="-2 -10 ${w + 4} ${h + 14}" style="--glow:${ink}" xmlns="http://www.w3.org/2000/svg">
   <defs>
     <linearGradient id="${id}edge" x1=".2" y1="0" x2=".9" y2="1">
       <stop stop-color="#f8ffff"/><stop offset=".25" stop-color="#80a4af"/><stop offset=".47" stop-color="#f4fff7"/><stop offset=".74" stop-color="#5e8e9c"/><stop offset="1" stop-color="#dfe9e1"/>
     </linearGradient>
     <linearGradient id="${id}film" x1="0" y1="0" x2="1" y2="1">
       <stop stop-color="#10505a"/><stop offset=".28" stop-color="#20393d"/><stop offset=".58" stop-color="#133544"/><stop offset="1" stop-color="#10202e"/>
     </linearGradient>
     <linearGradient id="${id}shine" x1="0" y1=".05" x2="1" y2=".8">
       <stop stop-color="#d5f8ff" stop-opacity=".35"/><stop offset=".32" stop-color="#c9ebee" stop-opacity="0"/>
       <stop offset=".62" stop-color="white" stop-opacity=".03"/><stop offset=".63" stop-color="white" stop-opacity=".13"/>
       <stop offset=".81" stop-color="white" stop-opacity=".03"/><stop offset="1" stop-color="white" stop-opacity=".16"/>
     </linearGradient>
     <clipPath id="${id}clip"><rect x="2" y="2" width="${W}" height="${H}" rx="1.5"/></clipPath>
   </defs>
   <rect x="-.8" y="1" width="${w}" height="${h}" rx="2.7" fill="#4c6774" stroke="#8eaab1" stroke-width=".45"/>
   <rect x="0" y="0" width="${w}" height="${h}" rx="2.7" fill="#4c65709c" stroke="url(#${id}edge)" stroke-width=".7"/>
   <rect x="1.4" y="1.4" width="${w - 2.8}" height="${h - 2.8}" rx="1.8" fill="url(#${id}film)" stroke="#bedfdf" stroke-width=".3"/>
   <rect x="${mid - 6}" y="2.4" width="12" height="3" rx="1.5" fill="#14242d" stroke="#8da6a9" stroke-width=".32"/>
   ${textile(w)}
   <g clip-path="url(#${id}clip)">
    <path stroke="#b4e6df" opacity=".26" stroke-width=".18" fill="none" d="M9 7v${h - 14} M${w - 9} 7v${h - 14} M1 20h${w} M1 ${h - 15}h${w} M${mid} 22v${h - 38}"/>
    <g opacity=".32" stroke="#d8ecea" stroke-width=".16" fill="none">${[7, 14, 21, 28].map((r) => `<circle cx="${mid}" cy="${h * 0.45}" r="${r}" stroke-dasharray="${r === 21 ? '1 .7' : 'none'}"/>`).join('')}</g>
    <g fill="#eff5eb" font-family="Arial,sans-serif">
     <text x="10" y="13.6" font-size="5.2" letter-spacing="-.18" font-weight="900">YAAR</text>
     <text x="10.4" y="17" font-size="1.5" letter-spacing=".36">ENCOUNTER PASS</text>
     <rect x="${w - 17}" y="10" width="6.3" height="2.5" fill="#ff733b"/>
     <text x="${w - 16.6}" y="11.86" font-family="monospace" font-size="1.56" font-weight="bold" fill="#15212b">${e(model)}</text>
    </g>
    <circle cx="${w * 0.52}" cy="${h * 0.374}" r="8.8" fill="#ff7239"/>
    <circle cx="${w * 0.52}" cy="${h * 0.374}" r="10.4" fill="none" stroke="#ffdfc1" stroke-width=".2"/>
    <path d="M0 ${h * 0.59}L10 ${h * 0.5} 18 ${h * 0.51} 29 ${h * 0.59 - 19} 48 ${h * 0.6}V${h}H0z" fill="#163943"/>
    ${contours(w, h)}
    <g stroke="#fd8148" stroke-width=".55">
     <path d="M11 23h5m-5 0v5 M${w - 11} 28v-5h-5 M11 ${h - 18}h5m-5 0v-5 M${w - 11} ${h - 23}v5h-5"/>
     <path d="M${w - 12} 35h-4m2-2v4 M13 ${h * 0.65}h5m-2.5-2.5v5"/>
    </g>
    <text x="12" y="${h - 20}" fill="white" font-family="monospace" font-size="2.3">${w} × ${h}  /  01</text>
    <rect x="2" y="${h - 14}" width="${W}" height="12" fill="#e3ebe0"/>
    ${bars
      .map((a) => {
        x += a + 0.34
        return `<rect x="${x}" y="${h - 10.5}" width="${a}" height="4.7" fill="#182632"/>`
      })
      .join('')}
    <path d="M4 ${h - 11}l2.4 5H4zm${w - 10} 0l2.4 5H${w - 6}z" fill="#ff682f"/>
    <rect x="1" y="1" width="${w}" height="${h}" fill="url(#${id}shine)"/>
   </g>
   ${dots
     .map(([x, y], i) =>
       side
         ? `<g transform="translate(${x} ${y})"><rect x="-1.04" y="-3.3" width="2.08" height="6.6" rx=".74" fill="#16252b" stroke="#ddd" stroke-width=".17"/><rect class="led" data-led="${i}" x="-.72" y="-2.8" width="1.44" height="5.6" rx=".4" fill="var(--glow)"/><rect class="led-core" x="-.24" y="-2.6" width=".48" height="5.2" fill="#fff"/></g>`
         : `<g transform="translate(${x} ${y})">
     <rect x="-1.76" y="-1.55" rx=".5" width="3.52" height="3.1" fill="#223d47" stroke="#93b9bf" stroke-width=".24"/>
     <circle data-led="${i}" class="led" r="1.24" fill="var(--glow)"/>
     <circle class="led-core" r=".71" fill="#fff"/>
    </g>`
     )
     .join('')}
    ${[
      [3, 3],
      [w - 3, 3],
      [3, h - 3],
      [w - 3, h - 3],
    ]
      .map(
        ([x, y]) => `<circle cx="${x}" cy="${y}" r=".68" fill="#b1bebe" stroke="#eef9f9" stroke-width=".27"/>`
      )
      .join('')}
  </svg>`
}
