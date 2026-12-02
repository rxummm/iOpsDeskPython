/**
 * 与后端 ErrorCode 枚举一一对应的业务错误码。
 * 只用于前端决定"用哪种文案"，不要用来做流程分支（流程分支一律看 HTTP 状态）。
 */
export const ERROR_CODES = {
  BAD_REQUEST: 1001,
  UNAUTHORIZED: 1002,
  ORDER_VERSION_CONFLICT: 1006,
  RECORD_NOT_FOUND: 2001,
  LOGIN_FAILED: 2002,
  NO_PERMISSION: 2003,
  INTERNAL_ERROR: 500,
}