import { createI18n } from 'vue-i18n'
import zhCN from './zh-CN.json'
import enUS from './en-US.json'
import { STORAGE_KEYS } from '../constants/storageKeys'
import { readString, writeString } from '../utils/storage'

function initialLocale() {
  const saved = readString(STORAGE_KEYS.locale)
  return saved === 'en-US' || saved === 'en' ? 'en-US' : 'zh-CN'
}

export const i18n = createI18n({
  legacy: false,
  globalInjection: true,
  locale: initialLocale(),
  fallbackLocale: 'zh-CN',
  messages: {
    'zh-CN': zhCN,
    'en-US': enUS,
  },
})

export function setLocale(locale) {
  const value = locale === 'en-US' || locale === 'en' ? 'en-US' : 'zh-CN'
  i18n.global.locale.value = value
  writeString(STORAGE_KEYS.locale, value)
  document.documentElement.lang = value
}

export function currentLocale() {
  return i18n.global.locale.value
}

setLocale(initialLocale())