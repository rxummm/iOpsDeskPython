import request from './request'

export function getMonitorJobs() {
  return request.get('/monitor/jobs')
}

export function getMonitorPerformance() {
  return request.get('/monitor/performance')
}

export function getMonitorMessages() {
  return request.get('/monitor/messages')
}

export function getMonitorSystem() {
  return request.get('/monitor/system')
}
