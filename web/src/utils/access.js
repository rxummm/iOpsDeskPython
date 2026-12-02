import { i18n } from '../i18n'

export function reasonText(reason) {
  if (reason === 'NOT_LOGGED_IN') return i18n.global.t('common.pleaseLogin')
  if (reason === 'NO_PERMISSION') return i18n.global.t('common.noPermission')
  return i18n.global.t('common.noAccess')
}