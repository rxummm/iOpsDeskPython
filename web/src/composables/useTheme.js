import { ref } from 'vue'
import { STORAGE_KEYS } from '../constants/storageKeys'
import { readString, writeString } from '../utils/storage'

/**
 * 主题管理（参考 RXAS400ADM 的 useTheme）：
 * - isDark：明暗切换（html.dark + localStorage）
 * - themeColor：5 种主色（html[data-theme] + localStorage），Element Plus 主色由 CSS 变量派生
 * - 模块加载立即应用，刷新时不会先闪默认色
 */
export const THEME_COLORS = [
  { name: 'default', color: '#409eff', labelKey: 'theme.colorDefault' },
  { name: 'green', color: '#67c23a', labelKey: 'theme.colorGreen' },
  { name: 'purple', color: '#9c27b0', labelKey: 'theme.colorPurple' },
  { name: 'orange', color: '#e6a23c', labelKey: 'theme.colorOrange' },
  { name: 'cyan', color: '#00bcd4', labelKey: 'theme.colorCyan' },
]

function normalizeColor(name) {
  return THEME_COLORS.some((option) => option.name === name) ? name : 'default'
}

const isDark = ref(readString(STORAGE_KEYS.theme) === 'dark')
const themeColor = ref(normalizeColor(readString(STORAGE_KEYS.themeColor)))

function applyTheme() {
  document.documentElement.classList.toggle('dark', isDark.value)
  if (themeColor.value === 'default') {
    document.documentElement.removeAttribute('data-theme')
  } else {
    document.documentElement.setAttribute('data-theme', themeColor.value)
  }
}

function persistTheme() {
  writeString(STORAGE_KEYS.theme, isDark.value ? 'dark' : 'light')
  writeString(STORAGE_KEYS.themeColor, themeColor.value)
}

applyTheme()

export function useTheme() {
  const toggleTheme = () => {
    isDark.value = !isDark.value
    applyTheme()
    persistTheme()
  }

  const setThemeColor = (name) => {
    themeColor.value = normalizeColor(name)
    applyTheme()
    persistTheme()
  }

  return { isDark, themeColor, themeColors: THEME_COLORS, toggleTheme, setThemeColor }
}