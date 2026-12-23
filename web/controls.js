import {
  e,
  attr,
  icon,
  button,
  tiny,
  empty,
  hint,
  stamp,
  date,
  title,
  field,
  swatches,
  toggle,
  submit,
  checked,
  selected,
  TOPICS,
  MODEL_NAMES,
  MODES_NOTE,
  signals,
} from './ui.js'
import { MODES, energyReasons, thresholds, RULES } from './wire.js'
import { ruleNote } from './collection.js'
import { checkpointNote, energyNote } from './energy.js'
import { flagNames, current } from './views.js'

export function connectForm() {
  const ok = !!navigator.bluetooth && isSecureContext && globalThis.crypto?.subtle
  return `<form data-form="connect" class="stack">
    <p>短按右键，独行、按需见面及其暂停状态请长按右键两秒。在蓝灯快闪后的 90 秒内选中这台 YAAR。首次连接可能需要系统配对。</p>
    ${!ok ? hint('当前环境无法使用网页蓝牙。请尝试桌面 Chrome 或 Edge、Android Chrome 的本机或 HTTPS 页面，或使用随项目提供的 Python 客户端。', 'alert', 'warn') : ''}
    ${field('设备归属码', 'owner', '', 100, 'password', 'required autocomplete="off" spellcheck="false" placeholder="32 位十六进制，或完整 YAAR1 码"')}
    <label class="upload btn">${icon('file', 17)} 从 owner.json ${'BarcodeDetector' in globalThis ? '或二维码图片' : ''}导入
     <input type="file" id="owner-file" accept="application/json,.json${'BarcodeDetector' in globalThis ? ',image/png,image/jpeg' : ''}"></label>
    ${toggle('small', '兼容短写入', '写卡、升级遇到系统长度限制时启用，速度较慢。', false)}
    ${hint('归属码在本机用于验证设备。首次关联时会把派生的发现密钥交给你登录的站点，请只使用可信站点。', 'lock')}
    <button type="submit" class="btn orange" ${ok ? '' : 'disabled'}>${icon('bluetooth')}选择蓝牙设备</button>
  </form>`
}
export function boardForm(d, b, bind = false) {
  const model = b.model
  return `<form data-form="board" data-unit="${attr(b.unit)}" data-bind="${+bind}" class="stack">
    <div class="row"><strong>${MODEL_NAMES[model]} · ${model}</strong><small class="mono">${e(b.unit?.slice(-8))}</small></div>
    ${field('设备昵称', 'label', b.label || MODEL_NAMES[model] + '通行证', 24, 'text', 'required')}
    ${field('展示身份', 'operator', b.operator || d.home.me.operator, 32, 'text', 'required placeholder="填入自己想展示的名字"')}
    ${swatches(b.color ?? d.home.me.color)}
    ${
      bind
        ? hint('仅关联当前登录档案。设备会收到新的本机身份。若写入站点时断网，重新连接后可再次关联。', 'link')
        : hint('这里修改挂件在本站的名片。发光颜色由设备设置单独控制。', 'info')
    }
    ${submit(bind ? '确认关联' : '保存名片')}
    ${!bind ? button('release', '解除关联', 'lock', 'danger text', `data-unit="${attr(b.unit)}"`) : ''}
  </form>`
}
export function chooseUnit(d) {
  const list = d.home?.devices || []
  return `<div class="stack">${list
    .map(
      (b) => `<button class="person-row" data-action="unit" data-unit="${attr(b.unit)}">
    ${icon('chip', 24)}<span><b>${e(b.label)}</b><small>${b.model} · ${e(b.operator)}</small></span>${icon('right', 16)}</button>`
    )
    .join('')}
    ${d.version?.demo && !list.length ? button('lab', '打开试验台', 'lab') : ''}
    ${hint('这里切换档案中的设备。真实挂件仍需通过归属码和蓝牙连接。')}
  </div>`
}
export function guide() {
  const rows = [
    ['单击右键', '开启 90 秒配置窗口，蓝灯快闪'],
    ['右键长按 2 秒', '在雷达和信标间切换'],
    ['左键长按 2 秒', '在同频和信标间切换'],
    ['双键长按', '暂停或恢复收发'],
    ['单击左键', '雷达下开启 15 秒贴贴意愿，同频下切换灯效，信标下翻纸卡'],
    ['双击左键', '切换电子纸的两页内容'],
    ['双击右键', '开始或取消预设计时'],
    ['双键短按', '记下当前时刻的书签'],
  ]
  return `<div class="stack">
    ${hint('配置连接中暂停扫描和按键交互。请先断开，再试以下操作。', 'bluetooth')}
    <dl class="details key-list">${rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join('')}</dl>
    <h3>按需见面</h3>
    <p>在展会收录里选择「只记主动」和雷达。短按左键邀请 15 秒，确认后最多再发 5.7 秒回执。再按左键或短按右键可取消。长按右键两秒连接，长按左键不会恢复持续广播。</p>
    ${button('crowd', '在虚拟展馆试一遍', 'play', 'wide')}
    <h3>独行时查下一声</h3>
    <p>固件 1.7 起，长按双键暂停后再长按左键即可独行。握住挂件，短按左键查下一次提醒。重新连接需长按右键两秒，切回社交模式请在设备设置中选择。</p>
    ${button('solo', '试试独行提醒', 'offline', 'wide')}
    <h3>两台互相确认</h3>
    <p>都开雷达，双方各点一次左键，远离其他正在贴贴的人，靠近并保持约 5 至 10 秒。看紫色灯逐渐点满。若附近有人信号相近，先分开再重试。</p>
    <h3>组队时按键会改变</h3>
    <p>单击左键集合，双击左键报告已就位，双击右键请同伴等一下，同时短按双键发起合影倒数。长按任一单键退组。</p>
    ${hint('间隔四十五秒都没收到同队的信号，开启提醒的设备会提示走散。信号受遮挡影响，不可用于安全定位。', 'alert')}
    ${button('lab', '在试验台练习', 'lab', 'wide')}
  </div>`
}
const opts = [
  ['自动表达贴贴意愿', '关闭时双方都需逐次按下左键。'],
  ['振动提醒', '低电时自动停止。'],
  ['安静灯光', '关闭普通相遇和同频灯效。独行时也关闭行程、查询和计时灯。'],
  ['组队代传', '有条件地转发短报，最多三跳。'],
  ['减少闪烁', '用渐变和进度光代替快速闪动。'],
  ['雷达省电', '缩短监听时间，可能错过快速经过的人。'],
  ['隐藏话题', '不广播，也不匹配下方话题。'],
  ['队友弱联提醒', '曾经相连、随后失联 45 秒时提醒。'],
]
export function configForm(c, supportsSolo = false, journal = null) {
  return `<form data-form="config" class="stack" id="cfg">
    <div class="modes">
      ${MODES.slice(0, supportsSolo ? 7 : 6)
        .map(
          (
            m,
            i
          ) => `<label ${i === 6 ? 'class="solo-option"' : ''}><input type="radio" name="mode" value="${i}"${checked(c.mode === i)}>
      <span>${icon(['stop', 'signal', 'radar', 'light', 'users', 'pin', 'offline'][i])}${m}${i === 6 ? ' · 只提醒自己' : ''}</span></label>`
        )
        .join('')}
    </div>
    <p id="mode-note">${e(ruleNote(journal?.rule, c.mode) || MODES_NOTE[c.mode])}</p>
    ${journal ? hint('收录规则为「' + RULES[journal.rule] + '」。修改模式仍保留该规则。可在首页的展会收录里更改。', 'journal') : ''}
    <div class="solo-help" data-only="6" ${c.mode === 6 ? '' : 'hidden'}>
      <b>左键查下一次提醒</b>
      <p>5 分钟内一振，超过 5 至 15 分钟两振，更久三振。两次分开的振动表示没有可用时间。</p>
      <p>重新连接需长按右键两秒，双键长按可暂停或恢复。练习入口在首页的快捷操作。</p>
      <small data-solo-warning role="status" ${(c.options & 6) === 4 ? '' : 'hidden'}>振动已关闭，又选了安静灯光。独行时将没有提醒输出。</small>
    </div>
    <div data-only="4" class="box stack" ${c.mode === 4 ? '' : 'hidden'}>
      ${field('四位临时队号', 'team', c.team ? String(c.team).padStart(4, '0') : '', 4, 'text', 'inputmode="numeric" placeholder="0001 至 9999"')}
      ${hint('队号由现场伙伴口头约定，附近任何人都可能加入。代传仅限四种灯光信号。')}
      <label class="field"><span>断开时发送</span><select name="call">${signals.map((s, i) => `<option value="${i}">${s}</option>`).join('')}</select></label>
    </div>
    <div data-only="5" ${c.mode === 5 ? '' : 'hidden'}>
      ${field('活动灯塔编号', 'anchor', c.anchor || '', 5, 'text', 'inputmode="numeric" placeholder="1 至 65535"')}
      ${hint('由活动维护者登记灯塔与编号后，其他人能在入档时点亮这处地点。')}
    </div>
    <div data-only="3" ${c.mode === 3 ? '' : 'hidden'}>
      <label class="field"><span>灯效</span><select name="effect">
        ${['心跳', '呼吸', '常亮'].map((v, i) => `<option value="${i}"${selected(c.effect === i)}>${v}</option>`).join('')}
      </select></label>
    </div>
    <label class="range"><span>亮度</span><input type="range" name="brightness" min="1" max="255" value="${c.brightness}"><output>${c.brightness}</output></label>
    <div class="stack" data-social ${c.mode === 6 ? 'hidden' : ''}>
    ${swatches(c.color)}
    <div class="divider"></div>
    <h3>遇见想聊的话题</h3>
    <p>你带来的小物或能做的事，遇到刚好需要它的人时，对应位置会亮起。灯光从上到下依次对应四项。</p>
    ${['我可以提供', '我正在找'].map((name, row) => `<div class="topics"><b>${name}</b>${TOPICS.map((s, i) => `<label><input type="checkbox" name="topic${4 * row + i}"${checked(c.topics & (1 << (4 * row + i)))}><span>${s}</span></label>`).join('')}</div>`).join('')}
    <div class="divider"></div>
    </div>
    ${field('双击右键计时，单位为分钟', 'timer', c.timer, 3, 'number', 'min="1" max="180" required')}
    ${opts
      .map(([t, n], i) => {
        const explain =
          i === 0 && journal?.rule === 3 ? '只记主动时不会自动贴贴。勾选后，换回其他规则可能立即启用。' : n
        const control = toggle('opt' + i, t, explain, c.options & (1 << i))
        return i === 1 || i === 2
          ? control
          : `<div data-social ${c.mode === 6 ? 'hidden' : ''}>${control}</div>`
      })
      .join('')}
    <div class="sticky-action">${submit('保存到设备', 'save')}</div>
  </form>`
}
export function decodeSettings(data) {
  const mix = (key) =>
    Array.from({ length: 8 }, (_, i) => (data.has(key + i) ? 1 << i : 0)).reduce((a, b) => a | b)
  const num = (key) => Number(data.get(key))
  if (!/^(?:\d{1,4})?$/.test(data.get('team')) || !/^(?:\d{1,5})?$/.test(data.get('anchor')))
    throw new Error('队号和灯塔编号需填数字')
  return {
    mode: num('mode'),
    effect: num('effect'),
    color: num('color'),
    options: mix('opt'),
    team: num('team'),
    timer: num('timer'),
    brightness: num('brightness'),
    topics: mix('topic'),
    anchor: num('anchor'),
  }
}

export const screenText = ['尚未刷新', '等待刷新', '刷新中', '驱动已完成', '刷新失败', '等待供电恢复']
export function diagnose(d) {
  const s = d.session?.state
  if (!s)
    return `<div class="stack"><p>连接后可以查看电压、存储、软件版本和硬件自测信息。</p>${button('connect', '连接设备', 'bluetooth', 'orange')}</div>`
  const rows = {
    通行证: s.model + ' · ' + (s.unit?.slice(-8) || '未绑定'),
    固件版本: s.version,
    电池电压: s.mv ? s.mv + ' mV' : '待读取',
    电源: s.usb
      ? (s.charging ? 'USB · 充电信号有效' : 'USB 接入') + (s.high ? ' · 高电流档' : ' · 限流档')
      : '电池',
    ...(s.usb && s.health?.usb ? { 接电趋势: energyNote(s.health) } : {}),
    ...(s.usbLimit ? { 灯光预算: s.health?.usbHold ? '曾检测到掉电，限亮至拔线' : '当前供电档位限亮' } : {}),
    校时: s.clock ? stamp(s.epoch) : '时间无效',
    ...(s.health
      ? {
          电量计: s.health.matched
            ? Math.round(s.health.percent) + '% · ' + s.health.mv + ' mV'
            : energyReasons[s.health.reason],
          板上时钟: s.health.backup
            ? '已校时'
            : s.health.conflict
              ? '时间不一致'
              : s.health.rtc
                ? '需校时'
                : '无响应',
          板上温度: s.health.boardC === null ? '无读数' : s.health.boardC + ' °C · 非电芯温度',
          重启续计: s.health.timerRestored ? '已恢复' : s.health.stored && s.timer ? '已备份' : '—',
        }
      : {}),
    记录空间: s.count + ' / 1536',
    批次编号: s.generation,
    无线丢弃: s.dropped + ' 包',
    电子纸: s.panel ? screenText[s.screen] : '未启用',
    ...(s.ringColdLimited
      ? { 灯环启动: `等待电源恢复并达到 ${(thresholds(s).ring / 1000).toFixed(2)} V` }
      : {}),
    ...(s.daylight
      ? {
          感光窗:
            ['手动', '随光', '遮光熄灯'][s.daylight.mode] +
            ' · 亮度上限 ' +
            Math.min(s.cfg.brightness, s.daylight.cap),
        }
      : {}),
    ...(s.lampHeld ? { 灯环保护: '已暂停自动启动' } : {}),
    故障标志: flagNames(s.faults).join('、') || (s.storageFault ? '存储写入失败' : '无'),
  }
  return `<div class="stack">
    <dl class="details">${Object.entries(rows)
      .map(([k, v]) => `<dt>${e(k)}</dt><dd>${e(v)}</dd>`)
      .join('')}</dl>
    ${
      s.lampHeld
        ? `<section class="stack">
      <h3>灯环已暂停</h3>
      <p>供电或通信反复异常。先检查电池、线束和灯控电路。若有发热、异味或变形，立即停止使用。确认排除故障后，可进行一次低亮绿灯检查。</p>
      ${!s.ringColdLimited ? button('lamp-check', '试亮一次', 'sync', 'orange') : hint(`电源恢复并达到 ${(thresholds(s).ring / 1000).toFixed(2)} V 后才允许试灯。`)}
      </section>`
        : s.faults & 4096
          ? hint('灯环电源曾异常。请检查供电和反馈线路。故障记录保留至重启。', 'alert')
          : ''
    }
    ${s.daylight ? button('daylight', '逐光 · 感光窗与试光', 'light', 'wide') : ''}
    ${s.daylight ? button('tide-demo', '落潮 · 十灯回光对照', 'light', 'wide', 'data-model="' + (s.model === 'EF47E' ? 'EF47E' : 'AK50E') + '"') : ''}
    ${s.faults & 16384 ? hint('感光窗异常。请检查侧窗与感光器连接。自动模式会停止彩灯，手动模式仍可使用。', 'alert') : ''}
    ${s.faults & 8192 ? hint('振动已停用。请先检查电池、振动马达和驱动器，排除故障后再重启。', 'alert') : ''}
    <div class="actions">${button('refresh-device', '重新读取', 'sync')}${s.bound && s.health ? button('energy', '留电到散场', 'battery') : ''}</div>
    ${
      !d.version?.demo
        ? `<h3>硬件自测</h3>
     <p>每种灯色点亮约 3 秒。振动持续约 85 毫秒。低电时不启动。</p>
     <div class="actions">${['停止', '红灯', '绿灯', '蓝灯', '振动'].map((x, i) => button('test', x, '', 'small', `data-index="${i}"${i === 4 && s.faults & 8192 ? ' disabled' : ''}`)).join('')}</div>
     ${s.bound ? button('update', '检查固件更新', 'download') : ''}`
        : hint('试验台模拟协议与闪存。它不测量电池、射频或实际硬件故障。', 'lab')
    }
  </div>`
}
export function timer(s) {
  const mins = Math.ceil(s.timer / 60000)
  return `<form data-form="timer" class="stack">
    <p>${mins ? '上次读取还剩约 ' + mins + ' 分钟。重新开始会替换原计时。' : '开始后可断开连接，时间到了挂件会提醒你并保存一条记录。'}</p>
    ${hint(checkpointNote(s.health), 'clock')}
    ${field('计时分钟数', 'minutes', s.cfg.timer, 3, 'number', 'min="1" max="180" required')}
    ${submit(mins ? '重新计时' : '开始计时', 'clock')}
    ${mins ? button('stop-timer', '停止计时', 'close') : ''}
  </form>`
}
export function syncForm(d) {
  const s = d.session.state
  return `<form data-form="sync" class="stack">
    <div class="box"><b>${e(current(d).label)} · ${s.count} 条</b><p class="mono">${s.model} / ${e(s.unit.slice(-8))}</p></div>
    ${field('上传城市，可不填', 'city', '', 24, 'text', 'autocomplete="off" placeholder="不使用手机定位"')}
    ${hint('先用设备归属码加密，暂存到此浏览器。只有站点完整保存并返回正确回执后，才会清除挂件中的同一批记录。', 'lock')}
    ${d.home ? `<button type="submit" class="btn orange" name="step" value="upload">${icon('sync')}暂存并入档</button>` : ''}
    <button type="submit" class="btn ${d.home ? '' : 'orange'}" name="step" value="local">${icon('save')}仅加密暂存</button>
    ${button('archives', '查看备份', 'journal', 'text')}
  </form>`
}
export function archives(d) {
  return `<div class="stack">
    <h3>此浏览器暂存</h3>
    <p>只有相应归属码能打开暂存内容。清除浏览器数据会删除暂存，建议另存文件。未确认时挂件仍保留原件。</p>
    ${
      d.local
        .map(
          (r, i) => `<div class="box">
      <b>${e(r.unit.slice(-8))} · ${r.count} 条</b><small>${stamp(r.at / 1000)} · 加密</small>
      <div class="actions">
        ${button('local-save', '导出', 'save', 'small', `data-index="${i}"`)}
        ${d.home ? button('local-upload', '补传', 'upload', 'small', `data-index="${i}"`) : ''}
        ${tiny('local-delete', '删除浏览器副本', 'bin', `data-index="${i}"`)}
      </div>
    </div>`
        )
        .join('') || empty('没有待同步的记录。', 'circle')
    }
    ${
      d.home
        ? `<label class="upload btn">${icon('file')} 从 JSON 补传（加密或电脑备份）<input id="import-archive" type="file" accept=".json,application/json"></label>
      <div class="divider"></div><h3>已经入档</h3>
      ${
        d.batches
          .map(
            (r, i) => `<div class="row">
        <span><b>${e(r.label)} · ${r.total} 条</b><small>${stamp(r.received)} · ${e(r.city || '未填城市')}</small></span>
        ${tiny('export-batch', '下载原始备份', 'download', `data-index="${i}"`)}
       </div>`
          )
          .join('') || empty('本站还没有收到记录。', 'journal')
      }`
        : ''
    }
  </div>`
}
export function unlockArchive(row) {
  return `<form class="stack" data-form="unlock">
    <p>正在补传设备末尾 ${e(row.unit.slice(-8))} 的 ${row.count} 条记录。没有连接对应挂件时，只入档，不会清空挂件。</p>
    ${field('归属码', 'owner', '', 100, 'password', 'required autocomplete="off"')}
    <label class="upload btn">${icon('file')} 从 owner.json 导入<input id="owner-file" type="file" accept=".json,application/json"></label>
    ${submit('解密并补传', 'upload')}
  </form>`
}
