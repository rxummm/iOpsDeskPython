import request from './request'

/** 审计日志查询（只读）。后端只提供 GET，没有写接口。 */
export function listAuditLogs(params) {
  return request.get('/admin/audit-logs', { params })
}
