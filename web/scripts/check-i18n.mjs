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
for (const file of walk(path.join(root, 'src'))) {
  const source = fs.readFileSync(file, 'utf8')
  for (const match of source.matchAll(CALL)) {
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

if (missing.length) {
  console.error(`i18n 缺失 ${missing.length} 项：`)
  for (const item of missing) console.error(`  - ${item}`)
  process.exit(1)
}

function flatten(object, prefix = '', out = []) {
  for (const [key, value] of Object.entries(object)) {
    const full = prefix ? `${prefix}.${key}` : key
    if (value && typeof value === 'object' && !Array.isArray(value)) flatten(value, full, out)
    else out.push(full)
  }
  return out
}

const zhKeys = flatten(messages['zh-CN'])
const unused = zhKeys.filter((key) => !keys.has(key))
console.log(`i18n OK：${keys.size} 个静态引用 key 在两个语言包中均存在`)
if (unused.length) {
  console.log(`提示：${unused.length} 个 key 未被静态引用（可能由动态 key 使用，仅为提示）：`)
  for (const key of unused.slice(0, 20)) console.log(`  - ${key}`)
  if (unused.length > 20) console.log(`  ... 其余 ${unused.length - 20} 个省略`)
}
