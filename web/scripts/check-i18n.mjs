/**
 * 校验源码里静态可分析的 i18n key 在 zh-CN / en-US 两个语言包中都存在（N-14）。
 *
 * 覆盖范围：t('x.y') / $t('x.y') / tc('x.y') / $tc('x.y')，以及同样写法
 * 的反引号静态字符串。含 ${...} 的模板串属于动态 key，静态无法校验，跳过。
 * 另外输出"语言包中未被静态引用"的 key 列表，帮助发现死文案；该项只告警不阻断。
 */
import fs from 'node:fs'
import path from 'node:path'

const root = path.resolve(import.meta.dirname, '..')
const locales = ['zh-CN', 'en-US']
const messages = Object.fromEntries(
  locales.map((locale) => [
    locale,
    JSON.parse(fs.readFileSync(path.join(root, 'src/i18n', `${locale}.json`), 'utf8')),
  ]),
)

function get(object, key) {
  return key.split('.').reduce((value, part) => (value == null ? undefined : value[part]), object)
}

function walk(dir, files = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name)
    if (entry.isDirectory()) walk(full, files)
    else if (/\.(vue|js)$/.test(entry.name)) files.push(full)
  }
  return files
}

// 静态 key 收集：支持 t/$t/tc/$tc 与单引号/双引号/反引号
const keys = new Set()
const CALL = /\b(?:t|\$t|tc|\$tc)\(\s*(['"`])([^'"`]+)\1/g
// 统一错误提示的 fallbackKey 也是语言包引用，之前没被收集，导致大量“未使用”误报
const FALLBACK_CALL = /\b(?:showError|showWarning)\(\s*[^,]+,\s*(['"`])([^'"`]+)\1/g
for (const file of walk(path.join(root, 'src'))) {
  const source = fs.readFileSync(file, 'utf8')
  for (const match of source.matchAll(CALL)) {
    const key = match[2]
    if (!key.includes('${')) keys.add(key)
  }
  for (const match of source.matchAll(FALLBACK_CALL)) {
    const key = match[2]
    if (!key.includes('${')) keys.add(key)
  }
}

const missing = []
for (const key of keys) {
  for (const locale of locales) {
    if (get(messages[locale], key) === undefined) missing.push(`${locale}: ${key}`)
  }
}

/**
 * 动态 key 校验（N-37）：
 * - 菜单 label（menu.${menuKey}）：菜单数据来自后端 DB，前端无法静态枚举全部键，
 *   因此校验「代码内已知的 menuKey」（router meta.menuKey + 三个根目录）必须成对出现；
 *   新增菜单时若忘记补翻译键，此处在 CI 直接阻断。
 * - 前端常量字典（constants/dict.js 里的 labelKey）：全部遍历校验。
 * - 动态 t('access.capLabel.${value}')：labelKey 枚举在 zh-CN 定义，en-US 必须一一对应。
 */
function flatten(object, prefix = '', out = []) {
  for (const [key, value] of Object.entries(object)) {
    const full = prefix ? `${prefix}.${key}` : key
    if (value && typeof value === 'object' && !Array.isArray(value)) flatten(value, full, out)
    else out.push(full)
  }
  return out
}
const zhKeys = flatten(messages['zh-CN'])
const dynamicMissing = []

function checkDynamic(key, source) {
  for (const locale of locales) {
    if (get(messages[locale], key) === undefined) dynamicMissing.push(`${locale}: ${key}（${source}）`)
  }
}

// 1) 根目录键 + 路由 meta.menuKey 集合
const rootKeys = ['menu.ROOT_PUBLIC', 'menu.ROOT_WORK', 'menu.ROOT_OPS']
rootKeys.forEach((key) => checkDynamic(key, 'root directory'))

const routerSource = fs.readFileSync(path.join(root, 'src/router/index.js'), 'utf8')
for (const match of routerSource.matchAll(/menuKey:\s*'([A-Z0-9_]+)'/g)) {
  checkDynamic(`menu.${match[1]}`, 'router meta.menuKey')
}

// 2) 前端常量字典的 labelKey（通过解析常量文件中的字符串字面量）
const dictSource = fs.readFileSync(path.join(root, 'src/constants/dict.js'), 'utf8')
for (const match of dictSource.matchAll(/labelKey:\s*'([A-Za-z0-9_.]+)'/g)) {
  checkDynamic(match[1], 'constants/dict.js')
}

// 3) access.capLabel 动态枚举：以 zh-CN 为准，en-US 需 1:1
const capPath = 'access.capLabel'
const capKeys = Object.keys(get(messages['zh-CN'], capPath) ?? {})
for (const cap of capKeys) {
  checkDynamic(`${capPath}.${cap}`, 'AccessManage capLabel')
}
// zh-CN 缺 capLabel 枚举时 Zamboni 提示
if (!capKeys.length) {
  console.error('  - 警告：zh-CN 未定义 access.capLabel，AccessManage 的动态标签将失效')
}

if (missing.length || dynamicMissing.length) {
  if (missing.length) {
    console.error(`i18n 缺失 ${missing.length} 项（静态引用）：`)
    for (const item of missing) console.error(`  - ${item}`)
  }
  if (dynamicMissing.length) {
    console.error(`i18n 缺失 ${dynamicMissing.length} 项（动态 key）：`)
    for (const item of dynamicMissing) console.error(`  - ${item}`)
  }
  process.exit(1)
}
// menu.* 由 t('menu.' + menuKey) 动态拼接，无法静态枚举，排除以免噪音淹没有效告警
const DYNAMIC_PREFIXES = ['menu.']
const unused = zhKeys.filter(
  (key) => !keys.has(key) && !DYNAMIC_PREFIXES.some((prefix) => key.startsWith(prefix)),
)
console.log(`i18n OK：${keys.size} 个静态引用 key 在两个语言包中均存在`)
if (unused.length) {
  console.log(`提示：${unused.length} 个 key 未被静态引用（可能由动态 key 使用，仅为提示）：`)
  for (const key of unused.slice(0, 20)) console.log(`  - ${key}`)
  if (unused.length > 20) console.log(`  ... 其余 ${unused.length - 20} 个省略`)
}