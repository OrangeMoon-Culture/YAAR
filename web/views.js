import { agendaSummary } from './agenda.js'
import { names as windowModes } from './daylight.js'
import { energyNote } from './energy.js'
import {
  e,
  attr,
  icon,
  button,
  tiny,
  avatar,
  empty,
  hint,
  stamp,
  clock,
  day,
  date,
  title,
  field,
  kpi,
  swatches,
  toggle,
  tabs,
  submit,
  TOPICS,
  MODEL_NAMES,
  MODES_NOTE,
  signals,
  pad,
  checked,
  selected,
} from './ui.js'
import { badge, layout } from './badge.js'
import { MODES, thresholds } from './wire.js'
import { DEFAULT_CFG } from './device.js'
import { ruleLabel } from './collection.js'

export const sections = {
  desk: ['home', '设备中枢', '中枢', 'Station'],
  journal: ['journal', '相遇手记', '手记', 'Encounters'],
  people: ['users', '同好通讯录', '同好', 'Contacts'],
  paper: ['paper', '电子纸制卡台', '制卡', 'Paper studio'],
  lab: ['lab', '四机试验台', '试验', 'Radio lab'],
  profile: ['person', '个人档案', '我的', 'Profile'],
}
export const scopes = {
  all: '全部',
  touch: '贴贴',
  marks: '书签',
  favorite: '收藏',
  anchors: '灯塔',
  own: '主动',
  passive: '被动',
}
const names = ['', '擦肩', '贴贴', '同队', '灯塔', '书签', '计时']
const symbols = ['', 'radar', 'heart', 'users', 'pin', 'bookmark', 'clock']
const ftitles = [
  '加速度计',
  '灯光驱动',
  '电压采集',
  '电子纸',
  '存储',
  '无线',
  '凭据',
  '升级',
  '队列溢出',
  '看门狗',
  '时钟',
  '硬件保护',
  '灯环电源未就绪',
  '振动驱动保护',
  '感光窗通信异常',
]
const msgTypes = {
  request: '想加你为好友',
  greet: '向你问好',
  resonance: '和你互相问候',
  passive: '在现场发现了你',
  accepted: '通过了你的申请',
  mutual: '和你确认了贴贴',
}
export const flagNames = (f) => ftitles.filter((_, i) => f & (1 << i))
export const brand = () =>
  `<div class="brand"><img width="42" height="42" src="/mark.svg" alt=""><div><strong>YAAR</strong><span>回声通行证</span></div></div>`
export function login(d, register = false) {
  const available = d.version != null
  return `<main class="gate" id="main">
    <section class="billboard">
      ${brand()}
      <div class="sweep"></div>
      <div class="pair">${badge('EF47', 2, 'long')}${badge('AK50', 1, 'short')}</div>
      <div class="motto"><span class="mono">FIELD SERIES &nbsp; / &nbsp; 01—02</span><h1>把相遇带回家。</h1><p>两种尺寸，一本手记。</p></div>
    </section>
    <section class="entry">
      <div class="entry-body">
        <p class="kicker">${icon('radar', 16)} ${d.version?.demo ? '演示站 · 临时数据' : available ? '本地站点' : '站点离线'}</p>
        <h1>${d.version?.demo ? '体验回声通行证' : !available ? '离线使用' : register ? '创建档案' : '欢迎回来'}</h1>
        ${
          d.version?.demo
            ? `<p>先用虚拟挂件试试。模拟数据和真实档案分开保存，关闭演示服务后会清除。</p>
        ${button('demo', '以云间的身份体验', 'play', 'orange wide', 'data-as="owner"')}
        ${button('demo', '切换到同伴视角', 'users', 'wide', 'data-as="friend"')}
        <small>此站只使用模拟设备。连接实物时，请启动正式站点。</small>`
            : available
              ? `<form data-form="${register ? 'register' : 'login'}" class="stack">
          ${field('登录名', 'account', '', 32, 'text', 'required minlength="3" autocomplete="username" placeholder="3 至 32 位英文字母、数字等"')}
          ${register ? field('昵称', 'nickname', '', 24, 'text', 'required autocomplete="nickname"') : ''}
          ${field('密码', 'password', '', 128, 'password', `required minlength="10" autocomplete="${register ? 'new-password' : 'current-password'}" placeholder="至少 10 个字符"`)}
          ${submit(register ? '创建并进入' : '登录', 'arrow')}
        </form>
        <div class="row">${button(register ? 'show-login' : 'show-register', register ? '已有档案，去登录' : '新建档案', null, 'text')}
          ${button('standalone', '仅控制设备', null, 'text')}</div>`
              : `<p>可以在本机调整挂件、制作纸卡、加密暂存记录。恢复连接后再同步到档案。</p>
          ${button('standalone', '打开离线工具', 'chip', 'orange wide')}${button('retry', '重新连接站点', 'sync', 'wide')}`
        }
        ${button('portrait', '全员入镜 · 离线合照', 'camera', 'wide portrait-entry')}
        ${button('meeting', '见面码 · 本机离线夹', 'swap', 'wide meet-entry')}
        <footer>${icon('lock', 15)} 归属码仅在浏览器中使用</footer>
      </div>
    </section>
  </main>`
}
export function shell(d) {
  const { route, home: h, version: v } = d
  const demo = v?.demo
  return `<aside class="side">
    ${brand()}
    <nav aria-label="主要功能">${Object.entries(sections)
      .map(
        ([k, [ico, full, short]]) =>
          `<button data-action="go" data-tab="${k}" class="navlink" ${k === route ? 'aria-current="page"' : ''}>
        ${icon(ico, 21)}<span>${full}</span><small>${short}</small></button>`
      )
      .join('')}</nav>
    <div class="side-footer">
      ${button('guide', '按键速查', 'info', 'side-btn')}
      ${button('archives', '备份与同步', 'save', 'side-btn')}
      <div class="station-status"><div><i class="lamp ${d.offline ? 'dead' : ''}"></i> ${d.offline ? '离线工具' : demo ? '演示站已连接' : '站点已连接'}</div>
      <small class="mono">YAAR / ${e(v?.version || 'OFFLINE')}</small></div>
    </div>
  </aside>
  <main id="main" tabindex="-1">
    <div class="topbar">
      <div class="crumb">${icon('radar', 16)} <span>回声通行证</span> <em>/</em> ${sections[route][1]}</div>
      ${brand()}
      <div class="tools">
        ${demo ? button('switch-demo', '演示模式', 'swap', 'demo-flag') : d.offline ? button('retry', '未联网', 'offline', 'demo-flag') : ''}
        ${d.local.length ? button('archives', '待同步 ' + d.local.length, 'save', 'text') : ''}
        ${tiny('guide', '按键速查', 'info', '', 'compact')}
        ${
          h
            ? `<div class="notify">${tiny('notices', '未读消息', 'bell')}${h.notifications.length ? `<b>${Math.min(h.notifications.length, 99)}</b>` : ''}</div>
           <button class="profile-btn" data-action="go" data-tab="profile" aria-label="${attr(h.me.nickname)} · 个人档案">${avatar(h.me, 32)}<b>${e(h.me.nickname)}</b></button>`
            : button('retry', '登录', 'person', 'text')
        }
      </div>
    </div>
    <div class="content">
      <header class="page-head">
        <div><p class="kicker">${sections[route][3]}</p><h1>${sections[route][1]}</h1></div>
        <div id="head-ops">${
          route === 'desk'
            ? button(
                d.session ? 'disconnect' : 'connect',
                d.session ? '断开连接' : demo ? '连接虚拟机' : '连接设备',
                'bluetooth',
                d.session ? '' : 'orange'
              )
            : route === 'journal'
              ? tiny('archives', '备份与同步', 'save') + button('refresh', '刷新', 'sync')
              : route === 'people'
                ? button('notices', '消息', 'bell')
                : route === 'profile' && h
                  ? button('logout', '退出登录', 'exit')
                  : route === 'paper'
                    ? button('paper-guide', '使用说明', 'info')
                    : ''
        }</div>
      </header>
      <div id="page"></div>
    </div>
  </main>`
}
export function current(d) {
  const s = d.session?.state
  const boards = d.home?.devices || []
  if (s)
    return (
      boards.find((x) => x.unit === s.unit) || {
        model: s.model,
        label: s.bound ? '待关联设备' : '新通行证',
        color: s.cfg.color,
      }
    )
  return (
    boards.find((x) => x.unit === d.unit) ||
    boards.find((x) => x.model === 'AK50') ||
    boards[0] || {
      model: d.bench?.model || 'AK50',
      label: d.version?.demo ? '虚拟通行证' : '我的通行证',
      color: 1,
    }
  )
}
export function preflight(d) {
  const s = d.session?.state
  const tasks = []
  const add = (good, icon, label, info, act, level = 1) => tasks.push({ good, icon, label, info, act, level })
  if (!s) {
    add(false, 'bluetooth', '连接后检查', '读取电压、存储和故障信息', 'connect')
    add(true, 'paper', '提前写好行程', '离线也能制作两张卡片', 'paper')
    add(true, 'info', '熟悉双键操作', '不用解锁手机也能做标记', 'guide')
    return tasks
  }
  if (!s.bound || (!current(d).unit && d.home)) add(false, 'link', '尚未关联', '绑定后能同步记录', 'bind')
  if (s.storageFault || s.faults || s.dropped)
    add(
      false,
      'alert',
      '设备诊断有提醒',
      flagNames(s.faults).join('、') || '检查闪存或接收队列',
      'diagnose',
      2
    )
  if (!s.bound) return tasks
  const start = thresholds(s).ring
  const enough = s.mv >= start && !s.low && s.mv <= 4280 && !s.ringColdLimited
  add(
    enough,
    'battery',
    enough ? '电压正常' : '检查电源',
    s.charging
      ? '正在充电'
      : s.low
        ? '电量低，先充电'
        : !s.mv
          ? '等待读数'
          : s.mv < start
            ? s.ringColdLimited
              ? `灯环暂停启动，等待 ${(start / 1000).toFixed(2)} V`
              : '建议出门前补电'
            : s.mv > 4280
              ? '电压超出预期'
              : '当前 ' + (s.mv / 1000).toFixed(2) + ' V',
    'diagnose',
    2
  )
  if (s.health) {
    const h = s.health
    add(
      false,
      'battery',
      h.target ? '散场保电 · ' + clock(h.target) + ' 留 ' + h.reserve + '%' : '留电到散场',
      energyNote(h),
      'energy',
      h.target && (h.stage === 2 || h.reason === 2 || h.reason === 3) ? 2 : 1
    )
  }
  if (s.daylight) {
    const v = s.daylight
    add(
      !v.fault,
      'light',
      '逐光 · ' + windowModes[v.mode],
      v.fault ? '感光窗通信异常，检查后重试' : '调节彩灯 · 试走一段明暗路线',
      'daylight',
      v.fault ? 2 : 1
    )
  }
  if (s.agenda) {
    const item = agendaSummary(s.agenda)
    if (d.agendaDraft && !item.warning) item.text = '连接曾中断，继续编辑临时草稿'
    add(false, 'clock', item.title, item.text, 'agenda', item.warning ? 2 : 1)
  }
  add(
    s.count < 1230,
    'journal',
    s.count < 1230 ? '记录空间充足' : '先备份相遇',
    `余 ${1536 - s.count} 条 · 总计 1,536 条`,
    'sync',
    2
  )
  if (s.journal) {
    const j = s.journal
    const blocked = (j.rule === 1 && !j.remaining[0]) || (j.rule === 2 && !j.remaining[1])
    add(
      !blocked && !j.full && !j.ioError,
      'journal',
      '展会收录 · ' + ruleLabel(s),
      j.ioError
        ? '存储异常，先检查挂件'
        : j.full
          ? '记录已满，先同步'
          : blocked
            ? '已进入留位区 · 仍可手动贴贴'
            : j.hand && s.cfg.mode === 2
              ? '短按左键邀请 · 长按右键重连'
              : '手动贴贴等可用 ' + j.remaining[3] + ' 格',
      'collection'
    )
  }
  if (s.panel)
    add(
      (s.cards & 3) === 3,
      'paper',
      s.cards === 3 ? '两页纸卡已写入' : '纸卡有空位',
      '把集合地点放在背面',
      'paper'
    )
  else
    add(
      !!s.clock,
      'clock',
      s.clock ? '挂件已校时' : '重新校时',
      s.clock ? '时刻来自当前浏览器' : '未校时的记录无法自动匹配',
      'diagnose'
    )
  add(
    false,
    'signal',
    s.cfg.mode === 0 ? '已选暂停模式' : s.cfg.mode === 6 ? '断开后开始独行' : '出发前断开连接',
    s.journal?.hand && s.cfg.mode === 2
      ? '待机时停止相遇收发 · 左键邀请'
      : s.next?.soloLock
        ? '停止扫描和广播 · 长按右键再连接'
        : s.cfg.mode === 0
          ? '不接收，停止广播'
          : '配置中暂停收发，断开后恢复',
    'disconnect'
  )
  return tasks
}

function toRow(item, short = false) {
  const { peer: p, kind: k } = item
  const name =
    p?.nickname ||
    item.title ||
    (k === 4 ? '待核实的灯塔' : k === 5 ? '此刻书签' : k === 6 ? '计时结束' : '匿名通行证')
  const bits = k <= 3 && item.topic ? TOPICS.filter((_, i) => item.topic & (1 << i)).join('、') : ''
  const what = k === 2 ? (item.mutual ? '双向贴贴' : '贴贴记录') : !item.own ? '被动相遇' : names[k]
  const note = [what, p?.operator, k === 6 ? item.aux + ' 分钟' : bits, !short && item.city]
    .filter(Boolean)
    .join(' · ')
  return `<button class="log-row" data-action="event" data-id="${item.id}">
    ${p ? avatar(p) : `<span class="avatar glyph">${icon(symbols[k])}</span>`}
    <span class="log-body"><b>${e(name)} ${item.favorite ? icon('star', 14, 'gold solid') : ''}</b><small>${e(note)}</small>
    ${!short && item.note ? `<span class="memo">${e(item.note)}</span>` : ''}</span>
    <span class="log-date">${item.stamp ? `<span>${day(item.stamp)}</span> ${item.own ? '' : '约'}${clock(item.stamp)}` : '时间未知'}</span>
    ${icon('right', 14)}
  </button>`
}
export function desk(d) {
  const h = d.home,
    b = current(d),
    s = d.session?.state,
    model = b.model
  const tasks = preflight(d)
  const online = !!s
  const launch = !s ? 'connect' : !s.bound || (h && !b.unit) ? 'bind' : 'sync'
  const mainLabel =
    launch === 'connect' ? '连接挂件' : launch === 'bind' ? '关联档案' : d.offline ? '暂存记录' : '同步记录'
  const stats = h?.stats
  return `<div class="overview">
    <section class="hero">
      <div class="sweep"></div>
      <div class="specimen">${badge(model, s?.cfg.color ?? b.color, 'hero', online)}<span class="mono">${layout(model).w + ' × ' + layout(model).h} MM &nbsp; / &nbsp; 示意</span></div>
      <div class="hero-content">
        <div class="hero-status"><i class="lamp ${online ? '' : 'dead'}"></i> ${online ? (d.version?.demo ? '模拟连接' : '蓝牙已连接') : '未连接'}
        <span class="mono">${e(model)}</span></div>
        <div class="device-name"><h2>${e(b.label)}</h2>${!online && (h?.devices.length > 1 || d.version?.demo) ? tiny('switch-unit', '切换挂件', 'swap') : b.unit ? tiny('edit-unit', '编辑设备', 'edit') : ''}</div>
        <p>${MODEL_NAMES[model]} · ${e(b.operator || '回声通行证')}${s ? ' · 固件 ' + e(s.version) : ''}</p>
        <div class="metrics">
          ${s?.health?.percent != null ? kpi(s.health.demo ? '模拟电量' : '电量估算', Math.round(s.health.percent), '%', 'battery') : kpi('电压', s && s.mv ? (s.mv / 1000).toFixed(2) : '—', s?.mv ? 'V' : '', 'battery')}
          ${kpi('待同步', online ? s.count : '—', online ? '条' : '', 'journal')}
          ${kpi('预设模式', s?.journal?.hand && s.cfg.mode === 2 ? '按需见面' : s ? MODES[s.cfg.mode] : '—', '', 'radar')}
        </div>
        <div class="actions">
          ${button(launch, mainLabel, launch === 'sync' ? 'sync' : 'bluetooth', 'orange')}
          ${button(s?.bound ? 'configure' : 'guide', s?.bound ? '设备设置' : '按键速查', s?.bound ? 'tune' : 'info', 'glass')}
        </div>
      </div>
    </section>
    <section class="panel flight">
      ${title('出发检查', '', tiny('diagnose', '检查设备', 'chip'))}
      <div class="checks">${tasks
        .map(
          (t) => `<button data-action="${t.act}" class="check">
        <i class="state-icon ${t.good ? 'ok' : t.level === 2 ? 'bad' : 'pending'}">${icon(t.good ? 'check' : t.icon, 17)}</i>
        <span><b>${e(t.label)}</b><small>${e(t.info)}</small></span>${icon('right', 15)}
      </button>`
        )
        .join('')}</div>
    </section>
    <section class="panel recent">
      ${title('最近相遇', '', button('journal', '全部手记', 'arrow', 'text'))}
      ${
        h?.timeline.items.length
          ? h.timeline.items
              .slice(0, 4)
              .map((i) => toRow(i, true))
              .join('')
          : empty(
              h ? '同步后，第一次相遇会出现在这里' : '登录后查看你的相遇手记',
              'radar',
              button(h ? 'guide' : 'retry', h ? '如何记录相遇' : '登录', null, 'text')
            )
      }
    </section>
    <div class="right-stack">
     ${
       stats
         ? `<section class="panel numbers">
        ${title('我的足迹', '', tiny('awards', '查看足迹与成就', 'medal'))}
        <div class="metrics">${kpi('相遇', stats.scans)}${kpi('好友', stats.friends)}${kpi('城市', stats.places)}</div></section>`
         : ''
     }
     <section class="panel shortcuts">
       ${title('快捷操作')}
       <div class="shortcuts-grid">
       ${[
         ['target', 'locate', '找挂件'],
         ['clock', 'timer', '倒计时'],
         ['paper', 'paper', '制卡'],
         ['save', 'archives', '备份'],
       ]
         .map(([i, a, n]) => `<button data-action="${a}">${icon(i, 22)}${n}</button>`)
         .join('')}
       </div>
       ${button('meeting', '见面码 · 当面互递', 'swap', 'wide meet-entry')}
       ${button('portrait', '全员入镜 · 倒数连拍', 'camera', 'wide portrait-entry')}
       ${button(s?.journal ? 'collection' : 'crowd', s?.journal ? '展会收录 · ' + ruleLabel(s) : '展会收录 · 模拟最后一格', 'journal', 'wide reserve-entry')}
       ${button('solo', '独行 · 试试下一声', 'offline', 'wide solo-entry')}
       ${button('tickets', '无料交换 · 做一份折票', 'swap', 'wide ticket-entry')}
     </section>
    </div>
  </div>`
}

export function journal(d) {
  const h = d.home
  if (!h) return signedOut()
  const items = d.history || h.timeline
  const s = h.stats
  return `<div class="columns">
   <div class="panel">
    ${tabs(scopes, d.scope, 'filter')}
    <div class="entries">
     ${items.items.length ? items.items.map((item) => toRow(item)).join('') : empty('这个分类还没有记录。')}
    </div>
    ${items.before ? button('more-events', '更早的记录', 'down', 'wide') : ''}
    ${hint('被动相遇只显示约略时间。书签和备注仅自己可见。', 'lock')}
   </div>
   <div class="right-stack">
    <section class="panel">
     ${title('相遇统计', '', tiny('awards', '成就与进度', 'medal'))}
     <div class="metrics">${kpi('已入档', s.archived)}${kpi('双向贴贴', s.mutual)}${kpi('书签', s.marks)}</div>
    </section>
    <section class="panel">
     ${title('点亮的城市', '自选上传城市或到访活动灯塔')}
     ${h.footprints.map((p) => `<div class="row light-row">${icon('pin', 18)}<strong>${e(p.city)}</strong><small>${e(p.source)} · ${date(p.stamp, true)}</small></div>`).join('') || empty('你可以在同步时选填所在城市。', 'pin')}
     ${button('anchors', '查看活动灯塔', 'compass', 'wide')}
    </section>
    <section class="panel">
      ${title('散场整理', '按书签与时间间隔为相遇分段')}
      ${button('review', '回看一天', 'journal', 'wide')}
    </section>
   </div>
  </div>`
}
export function eventInfo(item) {
  const k = item.kind,
    p = item.peer
  return `<div class="stack">
    ${p ? personRow(p) : `<h3>${e(item.title || names[k])}</h3>`}
    <dl class="details">
     <dt>时间</dt><dd>${item.own ? '' : '约 '}${stamp(item.stamp)}</dd>
     <dt>类型</dt><dd>${names[k]}${!item.own ? ' · 被动发现' : item.mutual ? ' · 双向确认' : ''}</dd>
     ${
       item.own
         ? `<dt>我的设备</dt><dd>${e(item.device)} · ${e(item.operator)}</dd>
       <dt>入档</dt><dd>${stamp(item.received)}</dd>`
         : ''
     }
     ${item.city ? `<dt>上传城市</dt><dd>${e(item.city)}</dd>` : ''}
     ${k <= 3 && item.topic ? `<dt>互补话题</dt><dd>${TOPICS.filter((_, i) => item.topic & (1 << i)).join('、')}</dd>` : ''}
     ${k === 4 ? `<dt>灯塔</dt><dd>#${item.anchor} · ${item.validated ? '已核对' : '未核对'}</dd>` : ''}
     ${item.rssi ? `<dt>接收强度</dt><dd>${item.rssi} dBm</dd>` : ''}
    </dl>
    <form data-form="note" class="stack" data-id="${item.id}">
      <label class="field"><span>私人备注</span><textarea name="note" rows="3" maxlength="200" placeholder="当时在哪个摊位，聊了什么…">${e(item.note)}</textarea></label>
      ${toggle('favorite', '加入收藏', '', item.favorite)}
      ${submit('保存备注')}
    </form>
   </div>`
}
function personRow(p, action = 'person') {
  const tip = p.star
    ? '已置顶'
    : p.given && p.got
      ? '已互相问候'
      : p.got
        ? '向你问好'
        : p.given
          ? '已问好'
          : p.city_match && p.operator_match
            ? '同城同好'
            : p.city_match
              ? '同城'
              : p.operator_match
                ? '同好'
                : ''
  return `<button class="person-row" data-action="${action}" data-tag="${e(p.tag)}">
    ${avatar(p, 46)}
    <span><b>${e(p.nickname)} ${p.star ? icon('star', 14, 'gold solid') : ''}</b>
    <small>${e(p.operator || '未设置身份')}${tip ? ' · ' + tip : ''}</small></span>${icon('right', 15)}
  </button>`
}
export function people(d) {
  if (!d.home) return signedOut()
  const { network: n, me } = d.home
  const req = n.received.length + n.sent.length
  const group = d.group
  const choices = {
    friends: '好友 ' + n.friends.length,
    requests: '申请 ' + req,
    find: '寻访',
    blocked: '已屏蔽',
  }
  const list = (rows, note = '暂无记录', action = 'person') =>
    rows.length ? rows.map((p) => personRow(p, action)).join('') : empty(note, 'users')
  const options = [
    ['all', '同城或同好'],
    ['operator', '同好'],
    ['city', '同城'],
    ['both', '同城且同好'],
  ]
  return `<div class="columns">
    <section class="panel">
      ${tabs(choices, group, 'group')}
      ${
        group === 'friends'
          ? `<label class="search">${icon('search')}<input type="search" aria-label="搜索好友" id="friend-search" placeholder="搜索昵称、展示身份"></label>
       <div id="friend-list">${list(n.friends, '在手记里点开同好的档案，或使用寻访认识新朋友。')}</div>`
          : group === 'requests'
            ? `<h3>收到的申请</h3>${list(n.received, '还没有收到申请。')}<h3>已发送</h3>${list(n.sent, '没有正在等待的申请。')}`
            : group === 'find'
              ? me.matchable
                ? `<form data-form="find" class="row find">
        <select name="filter" aria-label="匹配条件">${options.map(([key, name]) => `<option value="${key}"${selected(d.criteria === key)}>${name}</option>`).join('')}</select>
        ${submit('寻访', 'compass')}</form>
        ${list(d.matches || n.matched, '没有合适的匹配，稍后再来。')}`
                : empty(
                    '请在档案设置中开启寻访，选择城市或填写展示身份。',
                    'lock',
                    button('profile', '去设置', 'person')
                  )
              : list(n.blocked, '没有已屏蔽的用户。', 'unblock')
      }
    </section>
    <div class="right-stack"><section class="panel">
      ${title('今天的问候')}
      <div class="metrics">${kpi('收到', n.friends.filter((f) => f.got).length)}${kpi('送出', n.friends.filter((f) => f.given).length)}${kpi('双向', n.friends.filter((f) => f.got && f.given).length)}</div>
      ${n.friends
        .filter((f) => f.got && !f.given)
        .map((p) => personRow(p))
        .join('')}
      ${hint('每天可以给每位好友发一次问候，双方都回应时记为一次共鸣。', 'heart')}
    </section>
    <section class="panel">
      ${title('线下互认')}
      ${button('meeting', '见面码 · 当面互递', 'swap', 'wide')}<p>互扫见面码需另行确认，不要求开启线下互认。</p>
      <p>双方都开启互认后，带有效时间的相遇才会用于识别对方。自动加好友还需要双方同意并上传贴贴记录。</p>
      ${button('privacy', '查看隐私设置', 'lock', 'text')}
    </section></div>
  </div>`
}
export function contactCard(d, p) {
  const friend = d.home.network.friends.find((f) => f.tag === p.tag)
  const b = (op, label, ico, cls = '', on = false) =>
    button('contact', label, ico, cls, `data-tag="${e(p.tag)}" data-op="${op}" data-on="${+on}"`)
  return `<div class="stack">
    <div class="identity">${avatar(p, 64)}<div><h2>${e(p.nickname)}</h2><p>${e(p.operator || '未选择展示身份')}</p></div></div>
    <p>${e(p.intro || '这位同好还没留下介绍。')}</p>
    ${p.server || p.game_id || p.game_uid ? `<div class="box"><b>对好友展示</b><p>${e([p.server, p.game_id, p.game_uid].filter(Boolean).join(' · '))}</p></div>` : ''}
    <div class="actions">
      ${
        p.relationship === 'friend'
          ? (friend?.given
              ? mutedLabel(friend.got ? '今日已互相问候' : '今天已问好')
              : b('greet', friend?.got ? '回个问候' : '问好', 'heart', 'orange')) +
            b('star', friend?.star ? '取消置顶' : '置顶', 'star', '', !friend?.star) +
            b('remove', '移除好友', 'close', 'danger text')
          : p.relationship === 'received'
            ? b('accept', '接受申请', 'check', 'orange') + b('reject', '拒绝', 'close')
            : p.relationship === 'sent'
              ? b('withdraw', '撤回申请', 'close')
              : b('ask', '申请好友', 'plus', 'orange')
      }
    </div>
    ${b('block', '屏蔽这位同好', 'lock', 'danger text')}
  </div>`
}
const mutedLabel = (s) => `<span class="muted">${e(s)}</span>`
export function notices(h) {
  return h.notifications.length
    ? `<div class="stack">
    ${h.notifications
      .map(
        (
          n
        ) => `<button class="person-row" data-action="${n.peer ? 'person' : 'people'}" data-tag="${e(n.peer?.tag)}">
     ${avatar(n.peer)}<span><b>${e(n.peer?.nickname || '系统消息')}</b><small>${msgTypes[n.what] || '有一条新消息'} · ${stamp(n.stamp)}</small></span>${icon('right', 16)}</button>`
      )
      .join('')}
     ${button('mark-seen', '全部已读', 'check', 'wide')}
   </div>`
    : empty('已读完全部消息。', 'bell')
}
export function signedOut() {
  return `<div class="panel">${empty('档案数据仅在线登录后加载。离线可直接控制设备、加密暂存记录、制作卡片。', 'lock', button('retry', '回到登录', 'person'))}</div>`
}

export function profile(d) {
  if (!d.home) return signedOut()
  const { me: m, stats: s, devices, account } = d.home
  return `<div class="columns">
    <form data-form="profile" class="panel stack">
      ${title('我的名片', '昵称和展示身份用于同好间的辨认', avatar(m, 52))}
      <div class="two">${field('昵称', 'nickname', m.nickname, 24, 'text', 'required')}${field('展示身份', 'operator', m.operator, 32)}</div>
      ${field('自选城市', 'city', m.city, 24)}
      ${field('一句介绍', 'intro', m.intro, 96)}
      ${swatches(m.color)}
      <div class="divider" id="privacy"></div>
      ${title('隐私与互认', '随时关闭。城市由你选择，应用不请求定位。')}
      ${toggle('nearby', '线下互认', '允许同站点通过临时标识匹配相遇记录。', m.nearby)}
      ${toggle('touch', '贴贴后成为好友', '双方开启且成功提交对应贴贴时生效。', m.touch, m.nearby ? '' : 'disabled')}
      ${toggle('matchable', '开放寻访', '按同城或展示身份推荐。', m.matchable)}
      ${toggle('share_game', '仅向好友展示游戏资料', '只填公开资料，切勿填写游戏账号密码。', m.share_game)}
      <div class="two">${field('游戏昵称', 'game_id', m.game_id)}${field('游戏 UID', 'game_uid', m.game_uid)}</div>
      ${field('区服', 'server', m.server, 20)}
      ${submit('保存档案')}
    </form>
    <div class="right-stack">
      <section class="panel stack">
        ${title('我的通行证', '', tiny('connect', '连接设备', 'plus'))}
        ${
          devices
            .map(
              (b) => `<button class="person-row" data-action="edit-unit" data-unit="${e(b.unit)}">
          ${avatar({ nickname: b.model, color: b.color })}<span><b>${e(b.label)}</b><small>${b.model} · ${e(b.operator)}</small></span>${icon('right', 16)}</button>`
            )
            .join('') || empty('还没有关联设备', 'chip')
        }
        ${button('archives', '备份与同步', 'save')}
      </section>
      <section class="panel">
        ${title('足迹与成就', '', tiny('awards', '查看成就', 'medal'))}
        <div class="metrics">${kpi('活跃天数', s.days)}${kpi('连续天数', s.streak)}${kpi('已点亮', d.home.awards.filter((a) => a.earned).length)}</div>
        ${button('anchors', '城市灯塔', 'pin', 'wide')}
      </section>
      <section class="panel stack">
        ${title('站点账户', account)}
        ${d.version?.demo ? button('switch-demo', '切换体验身份', 'swap') : button('accounts', '管理登录名和密码', 'lock')}
        ${button('guide', '按键速查', 'info')}
        <small>YAAR · ${e(d.version?.version)} · <a href="/tinycrypt-license.txt" target="_blank" rel="noopener">软件许可</a></small>
      </section>
    </div>
  </div>`
}
export function accounts(h) {
  return `<div class="stack">
    <p>当前登录名 <b>${e(h.account)}</b></p>
    <p>关联同一档案的登录名共享设备、手记和好友。每个登录名单独设置密码。</p>
    ${h.accounts.map((a) => `<div class="row"><b>${e(a)}</b>${a !== h.account ? button('account', '移除', 'close', 'danger text', `data-op="remove" data-name="${attr(a)}"`) : '当前'}</div>`).join('')}
    ${button('account', '添加登录名', 'plus', '', 'data-op="add"')}
    ${button('account', '更改密码', 'lock', '', 'data-op="password"')}
    ${button('account', '注销整个档案', 'bin', 'danger text', 'data-op="erase"')}
  </div>`
}
export function accountForm(op, name = '') {
  return `<form class="stack" data-form="account" data-op="${op}">
    ${op === 'erase' ? hint('所有关联登录名、相遇和好友都将从站点删除，无法恢复。请先备份并解除设备关联。', 'alert', 'warn') : ''}
    ${op === 'remove' ? `<p>移除登录名 ${e(name)}</p><input type="hidden" name="account" value="${attr(name)}">` : ''}
    ${field('当前登录密码', 'password', '', 128, 'password', 'required minlength="10" autocomplete="current-password"')}
    ${op === 'add' ? field('新登录名', 'account', '', 32, 'text', 'required minlength="3" autocomplete="username"') : ''}
    ${['add', 'password'].includes(op) ? field('新密码', 'new_password', '', 128, 'password', 'required minlength="10" autocomplete="new-password"') : ''}
    ${op === 'erase' ? field('输入 DELETE 确认注销', 'confirm', '', 6, 'text', 'required pattern="DELETE"') : ''}
    ${submit('确认操作')}
  </form>`
}
export function awards(h) {
  const earned = h.awards.filter((a) => a.earned)
  return `<p>点亮 ${earned.length} / ${h.awards.length} 项 · 由本站相遇记录生成</p>
    <div class="award-grid">${h.awards
      .map(
        (a) => `<article class="award ${a.earned ? 'earned' : ''}">
      ${icon('medal', 28)}<b>${e(a.title)}</b><span>${e(a.group)} · ${a.earned ? date(a.earned, true) : a.progress + ' / ' + a.target}</span>
      <progress value="${a.earned ? a.target : Math.min(a.progress, a.target)}" max="${a.target}" aria-label="${attr(a.title)}"></progress>
    </article>`
      )
      .join('')}</div>`
}
export function anchors(h) {
  return `<div class="stack"><p>开雷达经过登记过的灯塔，同步时校验灯塔身份。活动信息由站点管理者维护。</p>
    ${
      h.anchors
        .map((a) => {
          const v = h.visits.find((x) => x.number === a.number)
          return `<div class="box stack"><div class="row"><b>${e(a.name)}</b><span class="mono">#${a.number}</span></div>
       <p>${e(a.city)} · ${e(a.address)}</p>
       <small>${a.until ? '开放至 ' + stamp(a.until) : '长期开放'}${v ? ' · 到访 ' + stamp(v.stamp) : ''}</small></div>`
        })
        .join('') || empty('本站还没有登记的活动灯塔。', 'pin')
    }
    ${h.visits.length ? title('我的到访') + h.visits.map((a) => `<div class="row"><span>${e(a.city)} · ${e(a.name)}</span><small>${date(a.stamp, true)}</small></div>`).join('') : ''}
    ${hint('签到只适合收藏。附近的信号不能证明谁到过哪里。', 'lock')}
  </div>`
}
