/**
 * 路由契约检查：
 * 1) name 唯一；
 * 2) 非 PUBLIC 路由必须有 menuKey，且格式为大写常量；
 * 3) menuKey 必须在两个语言包的 menu.* 中存在（侧边栏 fallback 与菜单管理页依赖）；
 * 4) meta.localeKey 必须在两个语言包中存在。
 *
 * RouteManage 页面直接读取 router.getRoutes()，所以本脚本通过校验同一份
 * 路由表，等价于校验 RouteManage 展示的 menuKey 与路由一致。
 */
import fs from 'node:fs'
import path from 'node:path'

const root = path.resolve(import.meta.dirname, '..')
const routerSource = fs.readFileSync(path.join(root, 'src/router/index.js'), 'utf8')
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

const routes = []
const routePattern = /\{\s*path:\s*['"]([^'"]*)['"],\s*name:\s*['"]([^'"]+)['"],[\s\S]*?meta:\s*\{([^{}]*)\}/g
for (const match of routerSource.matchAll(routePattern)) {
  const [, routePath, name, meta] = match
  routes.push({
    path: routePath,
    name,
    accessLevel: /accessLevel:\s*['"]([^'"]+)['"]/.exec(meta)?.[1] || 'PUBLIC',
    menuKey: /menuKey:\s*['"]([^'"]+)['"]/.exec(meta)?.[1] || '',
    localeKey: /localeKey:\s*['"]([^'"]+)['"]/.exec(meta)?.[1] || '',
  })
}

if (!routes.length) {
  console.error('未解析到任何路由，检查 scripts/check-routes.mjs 的正则是否与 router/index.js 匹配')
  process.exit(1)
}

const errors = []
const names = new Set()
for (const route of routes) {
  if (names.has(route.name)) errors.push(`重复的路由 name: ${route.name}`)
  names.add(route.name)

  if (route.accessLevel !== 'PUBLIC' && !route.menuKey) {
    errors.push(`非 PUBLIC 路由缺少 menuKey: ${route.name} (${route.path})`)
  }

  if (route.menuKey && !/^[A-Z][A-Z0-9_]*$/.test(route.menuKey)) {
    errors.push(`menuKey 格式应为大写常量: ${route.name} -> ${route.menuKey}`)
  }

  if (route.menuKey) {
    for (const locale of locales) {
      if (get(messages[locale], `menu.${route.menuKey}`) === undefined) {
        errors.push(`${locale} 缺少 menu.${route.menuKey}（路由 ${route.name}）`)
      }
    }
  }

  if (route.localeKey) {
    for (const locale of locales) {
      if (get(messages[locale], route.localeKey) === undefined) {
        errors.push(`${locale} 缺少 ${route.localeKey}（路由 ${route.name}）`)
      }
    }
  }
}

if (errors.length) {
  console.error(`路由契约检查失败（${errors.length} 项）：`)
  for (const item of errors) console.error(`  - ${item}`)
  process.exit(1)
}

console.log(`路由契约 OK：${routes.length} 条路由，${names.size} 个唯一 name`)
